"""Who-paid accuracy on data/eval/cases.jsonl: string matching vs SIE embeddings vs SIE embeddings + reranker.

A case is right when the method picks the gold customer, or abstains when gold is null.
"Wrong pick" (a confident match to the wrong shop) is the costly error: money lands in someone else's account.

Run: .venv/bin/python -m eval.run_eval
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from vasool import ledger, matcher  # noqa: E402
from vasool.agent import payer_from_narration  # noqa: E402
from vasool.sie_layer import SIE  # noqa: E402

FUZZY_MIN = 0.80
EMBED_MIN, EMBED_MARGIN = 0.55, 0.03


def score(preds: list[str | None], golds: list[str | None]) -> dict:
    n = len(golds)
    right = sum(p == g for p, g in zip(preds, golds))
    wrong = sum(p is not None and p != g for p, g in zip(preds, golds))
    abstain = sum(p is None for p in preds)
    pos = [(p, g) for p, g in zip(preds, golds) if g]
    neg = [(p, g) for p, g in zip(preds, golds) if not g]
    return {"accuracy": round(right / n, 3), "wrong_pick_rate": round(wrong / n, 3),
            "abstain_rate": round(abstain / n, 3),
            "recall_on_real_customers": round(sum(p == g for p, g in pos) / max(len(pos), 1), 3),
            "correct_no_match": f"{sum(p is None for p, _ in neg)}/{len(neg)}"}


def main() -> None:
    cases = [json.loads(line) for line in (ledger.DATA / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    queries = [payer_from_narration(c["text_or_narration"]) if c.get("input_kind", "").startswith("bank")
               else c["text_or_narration"] for c in cases]
    golds = [c.get("gold_customer_id") for c in cases]
    sie = SIE()
    cs = ledger.customers()
    out: dict = {"cases": len(cases), "customers": len(cs), "methods": {}, "per_case": []}

    t = time.time()
    fz = [matcher.fuzzy_baseline(q) for q in queries]
    fuzzy = [cid if s >= FUZZY_MIN else None for cid, s in fz]
    out["methods"]["String matching (rapidfuzz token_set)"] = score(fuzzy, golds) | {"ms_per_case": round((time.time() - t) * 1000 / len(cases), 1)}

    t = time.time()
    M = matcher.customer_matrix(sie)
    Q = sie.embed(queries, is_query=True, instruction=matcher.EMBED_INSTRUCTION)
    S = Q @ M.T
    emb = []
    for row in S:
        o = np.argsort(-row)
        ok = row[o[0]] >= EMBED_MIN and row[o[0]] - row[o[1]] >= EMBED_MARGIN
        emb.append(cs[o[0]]["id"] if ok else None)
    out["methods"]["SIE Qwen3-Embedding-4B only"] = score(emb, golds) | {"ms_per_case": round((time.time() - t) * 1000 / len(cases), 1)}

    t = time.time()
    full, raw = [], []
    for q, row in zip(queries, S):
        order = list(np.argsort(-row)[: matcher.SHORTLIST])
        ranked = sie.rerank(q, [(cs[i]["id"], matcher.profile(cs[i])) for i in order], matcher.RERANK_INSTRUCTION)
        raw.append(ranked)
        top, second = ranked[0][1], ranked[1][1]
        full.append(ranked[0][0] if top >= matcher.MIN_SCORE and matcher.logit(top) - matcher.logit(second) >= matcher.MIN_MARGIN else None)
    out["methods"]["SIE Qwen3-Embedding-4B + Qwen3-Reranker-4B (Vasool)"] = score(full, golds) | {
        "ms_per_case": round((time.time() - t) * 1000 / len(cases), 1)}

    # How the abstain thresholds trade accuracy against wrong picks (reranker scores).
    sweep = []
    for ms in (0.3, 0.5, 0.7, 0.9):
        for mm in (0.0, 1.0, 2.0, 3.0, 4.0):  # log-odds margin
            p = [r[0][0] if r[0][1] >= ms and matcher.logit(r[0][1]) - matcher.logit(r[1][1]) >= mm else None for r in raw]
            sweep.append({"min_score": ms, "min_margin": mm} | score(p, golds))
    out["threshold_sweep"] = sweep
    out["thresholds_used"] = {"min_score": matcher.MIN_SCORE, "min_margin": matcher.MIN_MARGIN,
                              "fuzzy_min": FUZZY_MIN, "embed_min": EMBED_MIN, "embed_margin": EMBED_MARGIN}
    for c, q, f, e, v, r in zip(cases, queries, fuzzy, emb, full, raw):
        out["per_case"].append({"case_id": c["case_id"], "language": c.get("language"), "query": q,
                                "gold": c.get("gold_customer_id"), "fuzzy": f, "embed": e, "vasool": v,
                                "top": r[0], "second": r[1]})
    out["sie_calls"] = len(sie.trace.calls)
    (ROOT / "eval" / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, m in out["methods"].items():
        print(f"{name:55s} acc {m['accuracy']:.3f}  wrong {m['wrong_pick_rate']:.3f}  abstain {m['abstain_rate']:.3f}  "
              f"no-match {m['correct_no_match']}")


if __name__ == "__main__":
    main()
