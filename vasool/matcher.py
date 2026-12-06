"""Who paid? Match a messy payer reference to one ledger customer, with a confidence, or say no match.

SIE does the work: Qwen3-Embedding-4B shortlists, Qwen3-Reranker-4B decides.
Thresholds come from eval/run_eval.py on data/eval/cases.jsonl.
"""

from __future__ import annotations

import hashlib
import json
import os

import numpy as np
from rapidfuzz import fuzz

from . import ledger
from .sie_layer import SIE

SHORTLIST = 8
MIN_SCORE = float(os.getenv("VASOOL_MIN_SCORE", "0.5"))  # reranker score below this: no match
# Reranker probabilities crowd near 1.0, so the margin is measured in log-odds: logit(top) - logit(second).
# 3.0 = zero wrong picks on the eval set (eval/results.json threshold_sweep).
MIN_MARGIN = float(os.getenv("VASOOL_MIN_MARGIN", "3.0"))  # below this: ask
EMBED_INSTRUCTION = ("Given how a payer is written in a bank narration, UPI note or WhatsApp message, "
                     "retrieve the matching customer record of an Indian FMCG distributor")
RERANK_INSTRUCTION = ("Does this customer record belong to the payer described in the query? Shop names may "
                      "be truncated, misspelt, transliterated (Malayalam/Hindi in Latin script), written as "
                      "the owner's name, or as a UPI handle. Different shops with similar names are NOT a match.")


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return float(np.log(p / (1 - p)))


def profile(c: dict) -> str:
    parts = [c["name"], f"owner {c.get('owner', '')}", c.get("city", ""), c.get("segment", ""),
             "also written as: " + "; ".join(c.get("aliases", [])),
             "bank: " + "; ".join(c.get("bank_names", [])), "upi: " + "; ".join(c.get("upi_vpas", []))]
    return " | ".join(p for p in parts if p.strip())


def _cache_path():
    key = hashlib.sha1(json.dumps([profile(c) for c in ledger.customers()]).encode()).hexdigest()[:12]
    return ledger.DATA / "cache" / f"customers-{key}.npy"


def customer_matrix(sie: SIE) -> np.ndarray:
    path = _cache_path()
    if path.exists():
        return np.load(path)
    m = sie.embed([profile(c) for c in ledger.customers()])
    path.parent.mkdir(exist_ok=True)
    np.save(path, m)
    return m


def match(sie: SIE, query: str, phone: str | None = None, use_rerank: bool = True) -> dict:
    """Returns {status: matched|ambiguous|no_match, customer_id, confidence, margin, candidates, via}."""
    cs = ledger.customers()
    q = sie.embed([query], is_query=True, instruction=EMBED_INSTRUCTION)[0]
    sims = customer_matrix(sie) @ q
    order = list(np.argsort(-sims)[:SHORTLIST])
    by_phone = ledger.by_phone(phone)
    if by_phone:
        idx = next(i for i, c in enumerate(cs) if c["id"] == by_phone["id"])
        if idx not in order:
            order[-1] = idx
    if use_rerank:
        ranked = sie.rerank(query, [(cs[i]["id"], profile(cs[i])) for i in order], RERANK_INSTRUCTION)
    else:
        ranked = [(cs[i]["id"], float(sims[i])) for i in order]
    top_id, top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = logit(top) - logit(second) if use_rerank else top - second
    cands = [{"customer_id": cid, "name": ledger.customer(cid)["name"], "score": round(s, 3)} for cid, s in ranked[:4]]
    status = "matched" if top >= MIN_SCORE and margin >= MIN_MARGIN else (
        "ambiguous" if top >= MIN_SCORE else "no_match")
    # A message from the customer's own registered phone that agrees with the text settles a close call.
    if status == "ambiguous" and by_phone and by_phone["id"] == top_id:
        status = "matched"
    return {"status": status, "customer_id": top_id if status == "matched" else None,
            "confidence": round(top, 4), "margin": round(margin, 2), "candidates": cands,
            "phone_match": by_phone["id"] if by_phone else None,
            "via": "Qwen3-Embedding-4B shortlist + Qwen3-Reranker-4B" if use_rerank else "Qwen3-Embedding-4B only"}


def fuzzy_baseline(query: str) -> tuple[str, float]:
    """What a plain string-matching tool does: best token_set_ratio over name + aliases."""
    best = max(((c["id"], max(fuzz.token_set_ratio(query.lower(), s.lower())
                             for s in [c["name"], *c.get("aliases", []), *c.get("bank_names", [])]) / 100)
                for c in ledger.customers()), key=lambda x: x[1])
    return best
