"""Every Superlinked SIE call Vasool makes goes through here, so each one is timed and logged.

The trace is what the UI's "SIE calls" panel and the README's proof section show.
"""

from __future__ import annotations

import io
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageOps
from sie_sdk import SIEClient
from sie_sdk.client.errors import ServerError, SIEConnectionError
from sie_sdk.types import Item

MODELS = {
    "transcribe": "openai/whisper-large-v3-turbo",
    "ocr": "lightonai/LightOnOCR-3-4B",
    "fields": "fastino/gliner2-large-v1",
    "decide": "fastino/GLiNER2.5-Decide",
    "embed": "Qwen/Qwen3-Embedding-4B",
    "rerank": "Qwen/Qwen3-Reranker-4B",
    "guard": "Qwen/Qwen3Guard-Gen-4B",
    "translate": "tencent/Hy-MT2-1.8B",
}
WAIT_S = 600  # cold Serverless models can take minutes to start
# SIE Serverless answers an output_schema call that finds nothing with HTTP 500 and this text.
EMPTY_RESULT = "without a valid conserved billing settlement"


@dataclass
class Call:
    op: str
    model: str
    ms: int
    ok: bool
    summary: str


@dataclass
class Trace:
    calls: list[Call] = field(default_factory=list)
    on_call: Callable[[Call], None] | None = None

    def add(self, call: Call) -> None:
        self.calls.append(call)
        if self.on_call:
            self.on_call(call)


class SIE:
    def __init__(self, trace: Trace | None = None) -> None:
        self.client = SIEClient()  # SIE_API_KEY -> SIE Serverless
        self.trace = trace or Trace()

    def _run(self, op: str, fn: Callable[[], Any], summarize: Callable[[Any], str]) -> Any:
        model = MODELS[op]
        t = time.perf_counter()
        for attempt in (1, 2):
            try:
                out = fn()
                break
            except (ServerError, SIEConnectionError) as e:  # SIE says these are safe to retry
                self.trace.add(Call(op, model, int((time.perf_counter() - t) * 1000), False, str(e)[:160]))
                if attempt == 2:
                    raise
                t = time.perf_counter()
            except Exception as e:  # noqa: BLE001 - logged, then re-raised to the caller
                self.trace.add(Call(op, model, int((time.perf_counter() - t) * 1000), False, str(e)[:160]))
                raise
        self.trace.add(Call(op, model, int((time.perf_counter() - t) * 1000), True, summarize(out)))
        return out

    # --- perception -----------------------------------------------------------------------

    def transcribe(self, path: Path, language: str | None = None) -> str:
        """Whisper via SIE. `language` (ISO code) from the sender's customer record when known;
        whisper auto-detect often hears Malayalam as Tamil, so a Tamil result is retried as Malayalam
        (this is a Kerala distributor)."""
        audio = {"data": path.read_bytes(), "format": path.suffix.lstrip(".").lower()}
        opts = {"timestamp_granularities": ["segment"]} | ({"language": language} if language else {})
        out = self._run(
            "transcribe",
            lambda: self.client.extract(MODELS["transcribe"], Item(id=path.name, audio=audio), options=opts,
                                        provision_timeout_s=WAIT_S),
            lambda r: _clip(_transcript(r)),
        )
        text = _transcript(out)
        if not language and re.search(r"[\u0B80-\u0BFF]", text):
            return self.transcribe(path, "ml")
        return text

    def ocr(self, path: Path) -> str:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        img.thumbnail((2048, 2048))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        out = self._run(
            "ocr",
            lambda: self.client.extract(MODELS["ocr"], Item(id=path.name, images=[buf.getvalue()]),
                                        provision_timeout_s=WAIT_S),
            lambda r: _clip(_ocr_text(r)),
        )
        return _ocr_text(out)

    def fields(self, text: str, schema: dict[str, str]) -> dict[str, str]:
        """GLiNER2 schema extraction. Values not literally present in the text are dropped."""
        sch = {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in schema.items()}}
        try:
            out = self._run(
                "fields",
                lambda: self.client.extract(MODELS["fields"], Item(text=text[:1500]), output_schema=sch,
                                            provision_timeout_s=WAIT_S),
                lambda r: _clip(str(r.get("data"))),
            )
        except Exception as e:  # noqa: BLE001
            if EMPTY_RESULT in str(e):
                return {}
            raise
        data = out.get("data") if isinstance(out.get("data"), dict) else {}
        squash = lambda s: re.sub(r"\s+", " ", s).strip().casefold()  # noqa: E731
        return {k: v for k, v in data.items() if isinstance(v, str) and v and squash(v) in squash(text)}

    def decide(self, text: str, question: str, options: dict[str, str]) -> dict[str, float]:
        """GLiNER2.5-Decide: probability per option."""
        sch = {"q": {"type": "choice", "instructions": question, "criteria": options}}
        out = self._run(
            "decide",
            lambda: self.client.extract(MODELS["decide"], Item(text=text[:700]), output_schema=sch,
                                        provision_timeout_s=WAIT_S),
            lambda r: _clip(str(((r.get("data") or {}).get("q") or {}).get("probabilities"))),
        )
        probs = ((out.get("data") or {}).get("q") or {}).get("probabilities") or {}
        return {k: float(v) for k, v in probs.items()}

    # --- matching -------------------------------------------------------------------------

    def embed(self, texts: list[str], is_query: bool = False, instruction: str | None = None) -> np.ndarray:
        out = self._run(
            "embed",
            lambda: self.client.encode(MODELS["embed"], [Item(text=t) for t in texts], is_query=is_query,
                                       instruction=instruction, provision_timeout_s=WAIT_S),
            lambda r: f"{len(r)} vectors",
        )
        m = np.array([np.asarray(r["dense"], dtype=np.float32) for r in out])
        return m / np.linalg.norm(m, axis=1, keepdims=True)

    def rerank(self, query: str, docs: list[tuple[str, str]], instruction: str) -> list[tuple[str, float]]:
        """docs: (id, text). Returns (id, score) best first."""
        out = self._run(
            "rerank",
            lambda: self.client.score(MODELS["rerank"], Item(text=query),
                                      [Item(id=i, text=t) for i, t in docs], instruction=instruction,
                                      provision_timeout_s=WAIT_S),
            lambda r: _clip(", ".join(f"{s['item_id']}={s['score']:.2f}" for s in r["scores"][:3])),
        )
        return [(s["item_id"], float(s["score"])) for s in out["scores"]]

    # --- outbound -------------------------------------------------------------------------

    def guard(self, text: str) -> tuple[str, list[str]]:
        """Qwen3Guard verdict for an outgoing message: (Safe|Controversial|Unsafe, categories)."""
        out = self._run(
            "guard",
            lambda: self.client.chat_completions(MODELS["guard"], [{"role": "user", "content": text}],
                                                 max_completion_tokens=64, provision_timeout_s=WAIT_S),
            lambda r: _clip(_chat_text(r)),
        )
        ans = _chat_text(out)
        v = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", ans, re.I)
        c = re.search(r"Categories:\s*(.+)", ans, re.I)
        cats = [x.strip() for x in c.group(1).split(",")] if c else []
        return (v.group(1).title() if v else "Unknown"), [x for x in cats if x and x.lower() != "none"]

    def translate(self, text: str, target: str = "English") -> str:
        prompt = f"Translate the following segment into {target}, without additional explanation.\n\n{text}"
        out = self._run(
            "translate",
            lambda: self.client.chat_completions(MODELS["translate"], [{"role": "user", "content": prompt}],
                                                 max_completion_tokens=400, provision_timeout_s=WAIT_S),
            lambda r: _clip(_chat_text(r)),
        )
        return _chat_text(out).strip()


# --- helpers --------------------------------------------------------------------------------

def _clip(s: str, n: int = 140) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _transcript(r: Any) -> str:
    data = r.get("data") if isinstance(r, dict) and isinstance(r.get("data"), dict) else {}
    segs = data.get("segments")
    if isinstance(segs, list) and segs:
        return " ".join(str(s.get("text", "")).strip() for s in segs if isinstance(s, dict)).strip()
    return str(data.get("text") or "").strip()


def _ocr_text(r: Any) -> str:
    """OCR markdown (HTML tables included) as plain lines, all regions joined."""
    parts = []
    for e in (r.get("entities") or []) if isinstance(r, dict) else []:
        if e.get("text"):
            t = re.sub(r"</t[dh]>", " ", e["text"], flags=re.I)
            t = re.sub(r"</tr>|<br\s*/?>", "\n", t, flags=re.I)
            t = re.sub(r"<[^>]+>", "", t).replace("**", "")
            parts.append("\n".join(x.strip() for x in t.splitlines() if x.strip()))
    return "\n".join(parts).strip()


def _chat_text(r: Any) -> str:
    try:
        return r["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        try:
            return r.choices[0].message.content or ""
        except AttributeError:
            return str(r)
