# Vasool — agent notes (read first)

Hackathon: Infer-a-Thon (Superlinked x GeekRoom), Track 1 "Agentic Businesses in India". Deadline Dec 7 2026.
Full brief: CONTEXT.md. Competition setup is done; do not run onboarding.

## Product
Vasool = payment-matching + collections agent for an Indian FMCG distributor.
Story company: **Malabar Fresh Distributors, Kozhikode (Kerala)**. Sells FMCG (atta, rice, oil, biscuits, Maggi, soaps)
to ~40 retailers (kirana shops, bakeries, hotels) across Kerala; some shop owners are Hindi-speaking migrants.
Customers pay via UPI/NEFT/cheque/cash and tell the distributor over WhatsApp (text, voice note, screenshot, chit photo).
Agent: reads incoming evidence, matches payer to ledger customer + open invoices (with confidence), allocates,
applies credit rules, drafts reply in customer's language, guard-checks it, queues money-moving actions for approval,
emits structured JSON (Tally-style receipt voucher).

## Stack
Python 3.12, `.venv` (uv). FastAPI backend + single static HTML/JS UI. Claude (`anthropic` SDK, model `claude-opus-5-5`)
plans/decides via tool calls. Superlinked SIE (`sie-sdk`, Serverless, env `SIE_API_KEY`) does all perception + matching:
whisper (voice), GLM-OCR/LightOnOCR (images), GLiNER2 (field extraction), Qwen3-Embedding + Qwen3-Reranker (matching),
GLiNER Decide/classify (intent), Qwen3Guard (outbound guard), translation.
Keys in `.env` (gitignored). Never print or commit keys.

## Data contract (data/)
- `data/ledger.json`: `{"company":{...},"customers":[...],"invoices":[...],"payments":[...]}`
  - customer: `id` (C001..), `name`, `aliases` (list, how people actually write it), `owner`, `phone`, `city`,
    `language` ("ml"|"hi"|"en"|"ta"), `upi_vpas` (list), `bank_names` (list of how name appears in bank narration),
    `credit_limit` (INR int), `terms_days` (int), `segment`, `notes`.
  - invoice: `id` ("MFD/25-26/0412"), `customer_id`, `date` (ISO), `due_date`, `amount` (INR float, 2dp), `balance`, `status` ("open"|"partial"|"paid"),
    `items` (short list of {sku,name,qty,rate}).
  - payment (history): `id`, `customer_id`, `date`, `amount`, `mode` ("UPI"|"NEFT"|"CHEQUE"|"CASH"), `ref`, `applied_to` (list of invoice ids), `days_late`.
- `data/bank/statement_2026-12-06.csv`: columns `date,narration,ref_no,credit,debit,balance` (HDFC-like export), messy narrations e.g.
  `UPI/CR/634512987123/SRI MURUGAN TRDRS/SBIN/murugan.trd@okaxis/Payment`.
- `data/inbox/<case_id>/message.json`: `{"case_id","channel":"whatsapp","from_phone","from_name_as_saved","received_at","text":<str|null>,"attachments":[{"type":"audio|image|csv|pdf","path":"relative file"}]}` plus the attachment files.
- `data/eval/cases.jsonl`: one labelled case per line: `{"case_id","input_kind","language","text_or_narration","gold_customer_id"|null,"gold_invoice_ids":[...],"gold_action":"auto_allocate|ask_clarification|hold_by_rule|needs_approval|no_match","notes"}`.

## Rules (deterministic, vasool/rules.py)
- Allocate to exact-amount invoice if unique, else oldest open first (FIFO).
- Short payment within 1% or ₹50: allocate, flag remainder. Discount/short claim > that: needs_approval.
- Amount matches 2+ invoices equally and no reference: ask_clarification.
- Customer match confidence < threshold or top-2 too close: ask_clarification / no_match (never guess).
- Any invoice > 60 days overdue or outstanding > credit_limit: hold new orders (hold_by_rule), reply politely.
- Every outbound message passes guard; anything committing money (write-off, discount, credit release) waits for human approval.
