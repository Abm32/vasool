"""Vasool's agent: one incoming WhatsApp message (+ attachments) in, one decision + reply + voucher out.

Flow:
  1. Perceive (SIE): voice -> whisper, photo -> LightOnOCR, CSV -> rows. Intent (GLiNER2.5-Decide),
     fields (GLiNER2).
  2. Reason (LLM, tool calls): match the payer (SIE embed + rerank), read the account, apply the
     deterministic rules in rules.py, write the reply in the customer's language.
  3. Check (SIE): Qwen3Guard on every outgoing message, back-translation for the approver;
     anything that commits money waits in the approval queue.
"""

from __future__ import annotations

import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from openai import OpenAI

from . import ledger, matcher, rules
from .sie_layer import SIE, Trace

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
MODEL = os.getenv("VASOOL_MODEL", "gpt-6.2-astra")
LANG_NAMES = {"ml": "Malayalam", "hi": "Hindi", "en": "English", "ta": "Tamil"}

INTENTS = {
    "payment_proof": "says or shows that money was paid or transferred",
    "promise_to_pay": "promises to pay an amount later, on a date",
    "deduction_or_dispute": "pays less, or disputes a bill, because of damage, shortage, discount or a wrong rate",
    "new_order": "asks for goods to be delivered",
    "question": "asks about a balance, bill or statement",
    "other": "none of these",
}
FIELDS = {
    "payer": "shop, business or person who paid",
    "amount_paid": "amount of money paid now, such as 12000 or ₹4,850.00",
    "invoice_number": "bill or invoice number",
    "transaction_ref": "UPI reference, UTR or cheque number",
    "payment_date": "date of the payment",
    "promised_amount": "amount promised to be paid later",
    "promised_date": "date or day when the rest will be paid",
    "deduction_reason": "reason for paying less",
}

SYSTEM = f"""You are Vasool, the accounts-receivable assistant of {{company}}, an FMCG distributor in Kerala.
Today is {ledger.TODAY.isoformat()}. Customers send payment proof and requests over WhatsApp in Malayalam,
Hindi, English or a mix. You get the evidence already read by Superlinked SIE models (transcripts, OCR,
extracted fields, intent probabilities). Your job:
1. Identify the payer with match_payer (never pick a customer yourself; if the tool says ambiguous or
   no_match, you must ask the sender instead of guessing). A message from a registered phone is a strong
   hint, but a payer named in the evidence must agree with it.
2. Read the account with get_account.
3. If money was paid, call allocate_payment with the amount and any bill numbers the sender named.
   If they also ask for goods, call check_order_policy with the amount paid now.
4. Decide one action: auto_allocate | ask_clarification | hold_by_rule | needs_approval | no_match.
   The rules' status wins: never override ask_clarification, needs_approval or hold_by_rule.
5. Write a short, warm WhatsApp reply in the sender's language (Malayalam script for ml, Devanagari or
   Hinglish matching the sender for hi). Mention amounts and bill numbers. Never promise a discount,
   credit release or write-off yourself: say the accounts team will confirm. Ask exactly one clear
   question when clarification is needed.
6. Call finish exactly once. Do not write anything after finish."""

TOOLS = [
    {"type": "function", "name": "match_payer", "strict": True,
     "description": "Match how the payer is written (name, alias, UPI handle, owner name) to one ledger customer "
                    "using SIE embeddings + reranker. Returns status matched|ambiguous|no_match with confidence.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["payer_text"],
                    "properties": {"payer_text": {"type": "string", "description": "payer as written, plus any city/owner clue"}}}},
    {"type": "function", "name": "get_account", "strict": True,
     "description": "Open invoices, outstanding, credit limit, days overdue and payment habits of a customer.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["customer_id"],
                    "properties": {"customer_id": {"type": "string"}}}},
    {"type": "function", "name": "allocate_payment", "strict": True,
     "description": "Apply the distributor's allocation rules to a received amount. Returns status and allocations.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["customer_id", "amount", "invoice_refs"],
                    "properties": {"customer_id": {"type": "string"}, "amount": {"type": "number"},
                                   "invoice_refs": {"type": "array", "items": {"type": "string"},
                                                    "description": "bill numbers the sender named, else []"}}}},
    {"type": "function", "name": "check_order_policy", "strict": True,
     "description": "May a new order be released on credit after today's payment? Applies overdue and credit-limit rules.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["customer_id", "payment_now"],
                    "properties": {"customer_id": {"type": "string"}, "payment_now": {"type": "number"}}}},
    {"type": "function", "name": "finish", "strict": True,
     "description": "Final decision and the reply to send.",
     "parameters": {"type": "object", "additionalProperties": False,
                    "required": ["action", "customer_id", "amount_paid", "mode", "transaction_ref", "reasons",
                                 "promise_to_pay", "order_request", "reply_language", "reply", "reply_english", "question_for_sender"],
                    "properties": {
                        "action": {"type": "string", "enum": ["auto_allocate", "ask_clarification", "hold_by_rule",
                                                              "needs_approval", "no_match"]},
                        "customer_id": {"type": ["string", "null"]},
                        "amount_paid": {"type": ["number", "null"]},
                        "mode": {"type": ["string", "null"], "enum": ["UPI", "NEFT", "CHEQUE", "CASH", None]},
                        "transaction_ref": {"type": ["string", "null"]},
                        "reasons": {"type": "array", "items": {"type": "string"}},
                        "promise_to_pay": {"type": ["object", "null"], "additionalProperties": False,
                                           "required": ["amount", "by_date"],
                                           "properties": {"amount": {"type": "number"},
                                                          "by_date": {"type": "string", "description": "ISO date"}}},
                        "order_request": {"type": ["string", "null"], "description": "goods asked for, in English"},
                        "reply_language": {"type": "string", "enum": ["ml", "hi", "en", "ta"]},
                        "reply": {"type": "string"},
                        "reply_english": {"type": "string", "description": "faithful English translation of reply, for the approver"},
                        "question_for_sender": {"type": ["string", "null"]}}}},
]


# --- perception -----------------------------------------------------------------------------

def script_lang(text: str) -> str | None:
    if re.search(r"[ഀ-ൿ]", text):
        return "ml"
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    if re.search(r"[஀-௿]", text):
        return "ta"
    return None


def read_bank_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        try:
            credit = float((r.get("credit") or "0").replace(",", "") or 0)
        except ValueError:
            continue
        if credit > 0:
            out.append({"date": r.get("date"), "narration": r.get("narration", ""), "ref": r.get("ref_no"),
                        "amount": credit})
    return out


def payer_from_narration(n: str) -> str:
    """UPI/CR/634512987123/SRI MURUGAN TRDRS/SBIN/murugan.trd@okaxis/Payment -> 'SRI MURUGAN TRDRS murugan.trd@okaxis'"""
    n = re.sub(r"MALABAR\s+FRESH(\s+DISTRIBUTORS)?", " ", n, flags=re.I)  # our own name as beneficiary
    parts = [p for p in re.split(r"[/\-]", n) if p.strip()]
    keep = [p for p in parts if not re.fullmatch(r"\s*(UPI|CR|NEFT|IMPS|CHQ|DEP|RTGS|[A-Z]{4}0?\w{6}|\d{6,}|[A-Z]{4})\s*", p)]
    return " ".join(keep).strip() or n


def perceive(sie: SIE, case_dir: Path, msg: dict) -> list[dict]:
    ev = []
    if msg.get("text"):
        ev.append({"kind": "text", "source": "WhatsApp text", "text": msg["text"]})
    for a in msg.get("attachments", []):
        p = case_dir / a["path"]
        if a["type"] == "audio":
            known = ledger.by_phone(msg.get("from_phone"))
            hint = known["language"] if known and known.get("language") in ("ml", "hi", "ta") else None
            ev.append({"kind": "voice", "source": p.name, "text": sie.transcribe(p, hint),
                       "read_by": "openai/whisper-large-v3-turbo via SIE"})
        elif a["type"] == "image":
            ev.append({"kind": "photo", "source": p.name, "text": sie.ocr(p),
                       "read_by": "lightonai/LightOnOCR-3-4B via SIE"})
        elif a["type"] == "csv":
            ev.append({"kind": "bank_csv", "source": p.name, "rows": read_bank_csv(p)})
    for e in ev:
        if "text" in e:
            e["language"] = script_lang(e["text"]) or ("en" if e["text"] else None)
    return ev


# --- the agent ------------------------------------------------------------------------------

def run_case(case_dir: Path, emit: Callable[[dict], None] | None = None) -> dict:
    emit = emit or (lambda e: None)
    msg = json.loads((case_dir / "message.json").read_text(encoding="utf-8"))
    trace = Trace(on_call=lambda c: emit({"type": "sie", "op": c.op, "model": c.model, "ms": c.ms,
                                          "ok": c.ok, "summary": c.summary}))
    sie = SIE(trace)
    t0 = time.time()
    emit({"type": "step", "text": "Reading the message and attachments with SIE"})
    ev = perceive(sie, case_dir, msg)
    emit({"type": "evidence", "evidence": ev})

    if any(e["kind"] == "bank_csv" for e in ev):
        result = run_statement(sie, msg, ev, emit)
    else:
        result = run_message(sie, msg, ev, emit)
    result["sie_calls"] = [c.__dict__ for c in trace.calls]
    result["seconds"] = round(time.time() - t0, 1)
    emit({"type": "result", "result": result})
    return result


def run_message(sie: SIE, msg: dict, ev: list[dict], emit) -> dict:
    text = "\n".join(e["text"] for e in ev if e.get("text"))
    emit({"type": "step", "text": "Classifying intent (GLiNER2.5-Decide) and pulling fields (GLiNER2)"})
    intent, fields = {}, {}
    try:  # helpful signals for the LLM, not required: a failure is logged in the trace and skipped
        intent = sie.decide(text, "What is the customer telling the distributor?", INTENTS) if text else {}
        fields = sie.fields(text, FIELDS) if text else {}
    except Exception as e:  # noqa: BLE001
        emit({"type": "step", "text": f"SIE extraction skipped: {str(e)[:120]}"})
    known = ledger.by_phone(msg.get("from_phone"))
    sender_lang = next((e["language"] for e in ev if e.get("language") and e["language"] != "en"), None) \
        or (known or {}).get("language") or "en"

    company = ledger.books()["company"]["name"]
    brief = {
        "whatsapp_from": {"phone": msg.get("from_phone"), "saved_as": msg.get("from_name_as_saved"),
                          "registered_customer": known and {"id": known["id"], "name": known["name"]}},
        "received_at": msg.get("received_at"),
        "evidence": [{k: e[k] for k in ("kind", "source", "language", "text") if k in e} for e in ev],
        "sie_intent_probabilities": intent,
        "sie_extracted_fields": fields,
        "sender_language_guess": sender_lang,
    }
    state: dict[str, Any] = {"match": None, "alloc": None, "policy": None, "account": None}

    def tool(name: str, args: dict) -> dict:
        if name == "match_payer":
            r = matcher.match(sie, args["payer_text"], msg.get("from_phone"))
            state["match"] = r
            emit({"type": "match", "match": r})
            return r
        if name == "get_account":
            if not ledger.customer(args["customer_id"]):
                return {"error": "unknown customer_id"}
            state["account"] = ledger.account(args["customer_id"])
            return state["account"]
        if name == "allocate_payment":
            r = rules.allocate(args["customer_id"], args["amount"], args["invoice_refs"])
            state["alloc"] = r
            emit({"type": "rule", "name": "allocation", "result": r})
            return r
        if name == "check_order_policy":
            r = rules.order_policy(args["customer_id"], args["payment_now"])
            state["policy"] = r
            emit({"type": "rule", "name": "order_policy", "result": r})
            return r
        return {"error": f"unknown tool {name}"}

    emit({"type": "step", "text": f"Reasoning with {MODEL} over SIE outputs"})
    final = llm_loop(SYSTEM.replace("{company}", company), brief, tool, emit)
    return assemble(sie, msg, ev, intent, fields, state, final, emit)


def llm_loop(system: str, brief: dict, tool, emit, max_turns: int = 10) -> dict:
    client = OpenAI()
    items: list[Any] = [{"role": "user", "content": json.dumps(brief, ensure_ascii=False, indent=1)}]
    for _ in range(max_turns):
        r = client.responses.create(model=MODEL, instructions=system, input=items, tools=TOOLS,
                                    reasoning={"effort": "medium"})
        items += r.output
        calls = [o for o in r.output if o.type == "function_call"]
        if not calls:
            items.append({"role": "user", "content": "Call finish now."})
            continue
        for c in calls:
            args = json.loads(c.arguments)
            if c.name == "finish":
                return args
            emit({"type": "tool", "name": c.name, "args": args})
            out = tool(c.name, args)
            items.append({"type": "function_call_output", "call_id": c.call_id,
                          "output": json.dumps(out, ensure_ascii=False, default=str)})
    raise RuntimeError("agent did not finish")


def assemble(sie: SIE, msg: dict, ev, intent, fields, state, final: dict, emit) -> dict:
    # The rules, not the model, have the last word on the action.
    action = final["action"]
    m, alloc, pol = state["match"], state["alloc"], state["policy"]
    # An order request from a matched customer always gets the credit check, even if the model skipped it.
    if pol is None and final.get("order_request") and m and m["status"] == "matched":
        pol = state["policy"] = rules.order_policy(m["customer_id"], final.get("amount_paid") or 0.0)
        emit({"type": "rule", "name": "order_policy", "result": pol})
    if m and m["status"] != "matched" and action in ("auto_allocate", "needs_approval", "hold_by_rule"):
        action = "ask_clarification" if m["status"] == "ambiguous" else "no_match"
    elif pol and not pol["release"]:
        action = "hold_by_rule"
    elif alloc and alloc["status"] in ("ask_clarification", "needs_approval"):
        action = alloc["status"]
    if action != final["action"]:
        final["reasons"].append(f"Overridden by rules: model said {final['action']}, rules require {action}.")

    emit({"type": "step", "text": "Guard-checking the outgoing reply with Qwen3Guard"})
    verdict, cats = sie.guard(final["reply"])
    english = final["reply_english"]
    money = action in ("needs_approval",) or (alloc and alloc.get("short_by")) or (pol and not pol["release"])
    # Unsafe never goes out; Controversial (or an unreadable verdict) waits for a person to read it.
    send = "blocked" if verdict == "Unsafe" else ("after_approval" if money or verdict != "Safe" else "auto")

    cust = ledger.customer(final["customer_id"]) if final.get("customer_id") and action != "no_match" else None
    voucher = None
    if cust and alloc and alloc.get("allocations") and final.get("amount_paid"):
        voucher = {"voucher_type": "Receipt", "date": ledger.TODAY.isoformat(), "party_ledger": cust["name"],
                   "amount": final["amount_paid"], "mode": final.get("mode"), "ref": final.get("transaction_ref"),
                   "bill_allocations": [{"bill": a["invoice_id"], "amount": a["amount"], "type": "Agst Ref"}
                                        for a in alloc["allocations"]],
                   "on_account": alloc.get("remainder", 0.0),
                   "discount_allowed": alloc.get("short_by") if alloc.get("status") == "auto_allocate" else None,
                   "post": "on_approval" if action != "auto_allocate" else "ready"}
    approvals = []
    if action == "needs_approval" and alloc:
        approvals.append({"what": f"Accept ₹{alloc.get('short_by', 0):,.2f} deduction claimed by {cust and cust['name']}",
                          "why": alloc["reasons"][-1]})
    if pol and not pol["release"]:
        approvals.append({"what": f"Release order on credit for {cust and cust['name']} despite hold",
                          "why": "; ".join(pol["reasons"]), "default": "keep hold"})
    if voucher and action == "auto_allocate":
        approvals.append({"what": f"Post receipt ₹{voucher['amount']:,.2f} for {cust['name']}", "why": "rules passed",
                          "default": "approve"})
    return {
        "case_id": msg.get("case_id"),
        "received_at": msg.get("received_at"),
        "from_phone": msg.get("from_phone"),
        "inputs": [{k: e[k] for k in ("kind", "source", "language", "text", "read_by") if k in e} for e in ev],
        "intent": dict(sorted(intent.items(), key=lambda kv: -kv[1])),
        "fields": fields,
        "payer_match": m,
        "account": state["account"],
        "allocation": alloc,
        "order_policy": pol,
        "decision": {"action": action, "reasons": final["reasons"], "promise_to_pay": final.get("promise_to_pay"),
                     "order_request": final.get("order_request")},
        "voucher": voucher,
        "reply": {"to": msg.get("from_phone"), "language": final["reply_language"], "text": final["reply"],
                  "english": english, "question": final.get("question_for_sender"),
                  "guard": {"model": "Qwen/Qwen3Guard-Gen-4B", "verdict": verdict, "categories": cats},
                  "send": send},
        "approvals": approvals,
        "llm": MODEL,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


def run_statement(sie: SIE, msg: dict, ev: list[dict], emit) -> dict:
    """A bank statement: every credit row is matched (SIE) and allocated (rules). No LLM needed."""
    rows = next(e["rows"] for e in ev if e["kind"] == "bank_csv")
    out = []
    for r in rows:
        q = payer_from_narration(r["narration"])
        m = matcher.match(sie, q)
        line = {"narration": r["narration"], "payer_query": q, "amount": r["amount"], "ref": r["ref"], "match": m}
        if m["status"] == "matched":
            refs = re.findall(r"(?:INV|BILL|MFD)\W*(\d{3,4})", r["narration"], re.I)
            line["allocation"] = rules.allocate(m["customer_id"], r["amount"], refs)
            line["action"] = line["allocation"]["status"]
            line["customer"] = ledger.customer(m["customer_id"])["name"]
        else:
            line["action"] = "ask_clarification" if m["status"] == "ambiguous" else "no_match"
        emit({"type": "statement_row", "row": line})
        out.append(line)
    summary = {a: sum(1 for x in out if x["action"] == a) for a in
               ("auto_allocate", "ask_clarification", "needs_approval", "no_match")}
    return {"case_id": msg.get("case_id"), "kind": "bank_statement", "inputs": [
        {"kind": "bank_csv", "source": next(e["source"] for e in ev if e["kind"] == "bank_csv"), "rows": len(rows)}],
        "rows": out, "summary": summary,
        "decision": {"action": "statement", "reasons": [f"{summary['auto_allocate']} of {len(out)} credits matched and "
                                                       "allocated; the rest wait for a person."]},
        "approvals": [{"what": f"Post {summary['auto_allocate']} receipts", "default": "approve"}],
        "generated_at": datetime.now().isoformat(timespec="seconds")}
