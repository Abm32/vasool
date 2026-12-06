"""Deterministic credit-control rules. The LLM proposes; these decide what is allowed.

Kept out of the model on purpose: a judge (or an auditor) can read every rule in one screen.
"""

from __future__ import annotations

from itertools import combinations

from . import ledger

TOLERANCE_ABS = 50.0  # ₹ short-payment we absorb without asking (bank charges, rounding)
TOLERANCE_PCT = 0.01
HOLD_DAYS = 60  # any invoice overdue longer than this blocks new orders


def allocate(cid: str, amount: float, refs: list[str] | None = None) -> dict:
    """Apply a received amount to a customer's open invoices.

    status: auto_allocate | ask_clarification | needs_approval
    """
    inv = ledger.open_invoices(cid)
    bal = {i["id"]: round(float(i["balance"]), 2) for i in inv}
    amount = round(float(amount), 2)
    reasons: list[str] = []

    # 1. invoices the customer named
    named = [ledger.invoice(r) for r in refs or []]
    named = [i for i in named if i and i["id"] in bal]
    if refs and not named:
        reasons.append(f"Reference(s) {refs} do not match any open invoice of this customer.")
    if named:
        target = round(sum(bal[i["id"]] for i in named), 2)
        return _settle(cid, amount, [i["id"] for i in named], bal, target, reasons + [
            f"Customer named {', '.join(i['id'] for i in named)} (balance ₹{target:,.2f})."])

    # 2. exact single-invoice match
    exact = [i for i, b in bal.items() if abs(b - amount) < 0.01]
    if len(exact) > 1:
        return {"status": "ask_clarification", "allocations": [], "remainder": amount,
                "candidates": exact,
                "reasons": reasons + [f"₹{amount:,.2f} equals {len(exact)} open invoices ({', '.join(exact)}) "
                                      "and the customer gave no bill number. Not guessing."]}
    if exact:
        return _settle(cid, amount, exact, bal, amount, reasons + [f"Amount equals invoice {exact[0]} exactly."])

    # 3. exact sum of 2-3 invoices, unique
    ids = list(bal)
    combos = [c for n in (2, 3) for c in combinations(ids, n) if abs(sum(bal[i] for i in c) - amount) < 0.01]
    if len(combos) == 1:
        return _settle(cid, amount, list(combos[0]), bal, amount,
                       reasons + [f"Amount equals invoices {' + '.join(combos[0])} together."])
    if len(combos) > 1:
        return {"status": "ask_clarification", "allocations": [], "remainder": amount,
                "candidates": [list(c) for c in combos],
                "reasons": reasons + [f"₹{amount:,.2f} can be made from {len(combos)} different invoice sets."]}

    # 4. oldest first
    return _fifo(amount, ids, bal, reasons + ["No bill number and no exact match: applied oldest invoice first."])


def _settle(cid: str, amount: float, ids: list[str], bal: dict, target: float, reasons: list[str]) -> dict:
    short = round(target - amount, 2)
    if short <= 0.005:  # paid in full (any extra stays on account as advance)
        res = _fifo(amount, ids + [i for i in bal if i not in ids], bal, reasons)
        return res
    if short <= max(TOLERANCE_ABS, TOLERANCE_PCT * target):
        allocs = [{"invoice_id": i, "amount": bal[i]} for i in ids]
        allocs[-1]["amount"] = round(allocs[-1]["amount"] - short, 2)
        return {"status": "auto_allocate", "allocations": allocs, "remainder": 0.0,
                "short_by": short, "reasons": reasons + [
                    f"Short by ₹{short:,.2f}, within tolerance: allocate and write off as discount allowed."]}
    allocs = _fifo(amount, ids, bal, [])["allocations"]
    return {"status": "needs_approval", "allocations": allocs, "remainder": 0.0, "short_by": short,
            "reasons": reasons + [f"Short by ₹{short:,.2f}, above tolerance. A person must approve the deduction "
                                  "or the balance stays open."]}


def _fifo(amount: float, ids: list[str], bal: dict, reasons: list[str]) -> dict:
    left, allocs = amount, []
    for i in ids:
        if left <= 0.005:
            break
        take = round(min(left, bal[i]), 2)
        allocs.append({"invoice_id": i, "amount": take, "closes_invoice": abs(take - bal[i]) < 0.01})
        left = round(left - take, 2)
    if left > 0.005:
        reasons = reasons + [f"₹{left:,.2f} more than all open invoices: kept on account as advance."]
    partial = any(not a["closes_invoice"] for a in allocs)
    if partial:
        reasons = reasons + ["Part payment: the last invoice stays partly open."]
    return {"status": "auto_allocate", "allocations": allocs, "remainder": left, "reasons": reasons}


def order_policy(cid: str, payment_now: float = 0.0) -> dict:
    """May we release a new order on credit? Checked after today's payment is applied."""
    acc = ledger.account(cid)
    out_after = round(acc["outstanding"] - payment_now, 2)
    reasons = []
    if acc["max_days_overdue"] > HOLD_DAYS:
        reasons.append(f"An invoice is {acc['max_days_overdue']} days overdue (limit {HOLD_DAYS}).")
    if acc["credit_limit"] and out_after > acc["credit_limit"]:
        reasons.append(f"Outstanding ₹{out_after:,.0f} after this payment is above the credit limit "
                       f"₹{acc['credit_limit']:,.0f}.")
    return {"release": not reasons, "status": "auto" if not reasons else "hold_by_rule",
            "outstanding_after_payment": out_after, "reasons": reasons or ["Within limit and terms."]}
