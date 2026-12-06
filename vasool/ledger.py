"""The distributor's books: customers, invoices, payment history. Plain JSON, loaded once."""

from __future__ import annotations

import json
from datetime import date
from functools import cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TODAY = date(2026, 12, 6)  # the story's "today"; the demo data is generated around it


@cache
def books() -> dict:
    return json.loads((DATA / "ledger.json").read_text(encoding="utf-8"))


def customers() -> list[dict]:
    return books()["customers"]


def customer(cid: str) -> dict | None:
    return next((c for c in customers() if c["id"] == cid), None)


def by_phone(phone: str | None) -> dict | None:
    norm = lambda p: "".join(ch for ch in (p or "") if ch.isdigit())[-10:]  # noqa: E731
    return next((c for c in customers() if phone and norm(c.get("phone")) == norm(phone)), None)


def open_invoices(cid: str) -> list[dict]:
    inv = [i for i in books()["invoices"] if i["customer_id"] == cid and float(i["balance"]) > 0.005]
    return sorted(inv, key=lambda i: (i["date"], i["id"]))


def invoice(ref: str) -> dict | None:
    """Find an invoice by full id or by the number people actually type ("0398", "bill 398")."""
    digits = "".join(ch for ch in ref if ch.isdigit()).lstrip("0")
    for i in books()["invoices"]:
        if i["id"] == ref or (digits and i["id"].split("/")[-1].lstrip("0") == digits):
            return i
    return None


def account(cid: str) -> dict:
    """What a credit controller looks at before deciding."""
    c = customer(cid) or {}
    inv = open_invoices(cid)
    outstanding = round(sum(float(i["balance"]) for i in inv), 2)
    overdue = [i for i in inv if date.fromisoformat(i["due_date"]) < TODAY]
    max_days = max(((TODAY - date.fromisoformat(i["due_date"])).days for i in overdue), default=0)
    hist = [p for p in books().get("payments", []) if p["customer_id"] == cid]
    late = [p.get("days_late", 0) for p in hist]
    return {
        "customer_id": cid,
        "name": c.get("name"),
        "language": c.get("language"),
        "credit_limit": c.get("credit_limit"),
        "terms_days": c.get("terms_days"),
        "outstanding": outstanding,
        "open_invoices": [{k: i[k] for k in ("id", "date", "due_date", "amount", "balance")} for i in inv],
        "max_days_overdue": max_days,
        "payments_last_6m": len(hist),
        "avg_days_late": round(sum(late) / len(late), 1) if late else 0,
        "notes": c.get("notes", ""),
    }
