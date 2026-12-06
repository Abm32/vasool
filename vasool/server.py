"""HTTP API + static UI. Run: .venv/bin/uvicorn vasool.server:app --port 8000"""

from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import ledger
from .agent import run_case

ROOT = Path(__file__).resolve().parent.parent
INBOX = ledger.DATA / "inbox"
RESULTS = ROOT / "results"  # committed: example outputs judges can read
APPROVALS = ROOT / "runs" / "approvals.jsonl"
(ROOT / "runs").mkdir(exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Vasool")
app.mount("/data", StaticFiles(directory=ledger.DATA), name="data")


def _case_dir(case_id: str) -> Path:
    d = (INBOX / case_id).resolve()
    if d.parent != INBOX.resolve() or not (d / "message.json").exists():
        raise HTTPException(404, "no such case")
    return d


@app.get("/api/cases")
def cases():
    out = []
    for d in sorted(INBOX.iterdir()):
        if (d / "message.json").exists():
            m = json.loads((d / "message.json").read_text(encoding="utf-8"))
            for a in m.get("attachments", []):
                a["url"] = f"/data/inbox/{d.name}/{a['path']}"
            res = RESULTS / f"{d.name}.json"
            m["case_id"] = d.name
            m["has_result"] = res.exists()
            out.append(m)
    return out


@app.get("/api/results/{case_id}")
def result(case_id: str):
    p = RESULTS / f"{_case_dir(case_id).name}.json"
    if not p.exists():
        raise HTTPException(404, "not run yet")
    return json.loads(p.read_text(encoding="utf-8"))


@app.get("/api/run/{case_id}")
def run(case_id: str):
    """Server-sent events: step / sie / evidence / tool / match / rule / statement_row / result / error."""
    d = _case_dir(case_id)
    q: queue.Queue = queue.Queue()

    def work():
        try:
            res = run_case(d, q.put)
            (RESULTS / f"{d.name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                     encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - shown in the UI
            q.put({"type": "error", "text": f"{type(e).__name__}: {e}"})
        q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while True:
            e = q.get()
            if e is None:
                yield "event: done\ndata: {}\n\n"
                return
            yield f"data: {json.dumps(e, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/upload")
async def upload(phone: str = Form(""), text: str = Form(""), files: list[UploadFile] = File(default=[])):
    """A new WhatsApp message typed or dropped in the UI (try your own voice note or photo)."""
    cid = f"U{int(time.time())}"
    d = INBOX / cid
    d.mkdir(parents=True)
    atts = []
    for f in files:
        name = Path(f.filename or "file").name
        (d / name).write_bytes(await f.read())
        ext = name.rsplit(".", 1)[-1].lower()
        kind = ("audio" if ext in ("mp3", "ogg", "opus", "wav", "m4a") else
                "image" if ext in ("png", "jpg", "jpeg", "webp") else "csv" if ext == "csv" else "pdf")
        atts.append({"type": kind, "path": name})
    msg = {"case_id": cid, "channel": "whatsapp", "from_phone": phone or None, "from_name_as_saved": None,
           "received_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "text": text or None, "attachments": atts}
    (d / "message.json").write_text(json.dumps(msg, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"case_id": cid}


@app.get("/api/ledger")
def ledger_view():
    b = ledger.books()
    return {"company": b["company"],
            "customers": [ledger.account(c["id"]) | {"city": c.get("city"), "phone": c.get("phone")}
                          for c in b["customers"]]}


@app.post("/api/approvals/{case_id}")
def approve(case_id: str, body: dict):
    """body: {"item": <index>, "decision": "approve"|"reject", "by": "name"}. Append-only audit log."""
    rec = {"case_id": case_id, **body, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with APPROVALS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


@app.get("/api/approvals")
def approvals():
    if not APPROVALS.exists():
        return []
    return [json.loads(line) for line in APPROVALS.read_text(encoding="utf-8").splitlines() if line.strip()]


@app.get("/api/eval")
def eval_report():
    p = ROOT / "eval" / "results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


app.mount("/web", StaticFiles(directory=ROOT / "web", check_dir=False), name="web")
