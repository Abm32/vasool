# Vasool: payments in, ledger right, in any language

**Workflow:** At an Indian FMCG distributor, an accounts clerk matches every incoming payment to the right shop and invoice by hand, chases the rest over WhatsApp, and decides whether a late payer gets more goods on credit. Today that is a phone, a bank app, a notebook and Tally.
**Input:** WhatsApp messages in Malayalam, Hindi, Hinglish and English: voice notes, payment-screenshot photos, photos of handwritten collection slips, typed text, plus the bank's UPI/NEFT statement export (CSV).
**Action:** Vasool identifies the payer (with a confidence, or says it can't), allocates the money to invoices under the distributor's rules, holds or releases new orders, writes a Tally-style receipt voucher (JSON) and a reply in the sender's language. A guard model checks every reply; anything that commits money waits for a person.
**Proof:** On 80 labelled payer references, Vasool's SIE matcher scores 96.3% with zero wrong picks, against 86.3% (2 wrong picks) for string matching ([eval](#measured)). The demo runs 7 real cases end to end, each showing the SIE calls it made.

Superlinked has permission to republish this project as an example.

**Demo video:** https://youtu.be/GTI1u1XvsaY · **Deck:** https://abm32.github.io/vasool/deck/

---

## Why this problem

Indian SMEs take 73 days on average to pay invoices, though 82.6% of invoices carry 0-30 day terms ([Recordent Indian SME Receivables Report 2026](https://www.thehindu.com/news/cities/Coimbatore/msmes-continue-to-face-issues-related-to-delayed-payments-finds-a-study/article71158728.ece)); an estimated ₹8.1 lakh crore is stuck in delayed MSME payments ([India Today, Apr 2026](https://www.indiatoday.in/business/story/msmes-india-struggle-with-rs-8-lakh-crore-delayed-payments-2897157-2026-04-17)). For a distributor the problem starts one step earlier: knowing **who** paid **what** for **which bill**. The bank says `UPI/CR/634512987123/SRI MURUGAN TRDRS/SBIN/...`. The customer sends a Hindi voice note. The salesman photographs a cash slip. Nobody writes the bill number.

## What it does (the demo cases)

| Case | Input | Language | What Vasool does |
|---|---|---|---|
| D1 | Bank statement CSV, 21 credits | English narrations | Matches truncated payer names (`SRI MURUGAN TRDRS` → Sree Murugan Traders), allocates each; 19 matched, 2 unknown payers sent to a person |
| D2 | Voice note | Hindi | Transcribes, books ₹12,000 oldest-first, records the promise to pay ₹8,000 by Saturday, replies in Hindi |
| D3 | Payment screenshot | English | ₹4,850 equals two open bills and no bill number: **asks which one** instead of guessing |
| D4 | Text + screenshot | Malayalam | Customer short-paid ₹500 for damaged biscuits: allocation proposed, **deduction waits for approval** |
| D5 | Voice note | Malayalam | Pays ₹5,000 and orders 30 bags of atta, but has a bill 64 days overdue: **order held by rule**, polite Malayalam reply |
| D6 | Photo of handwritten cash slip | English + Malayalam | Reads the slip, books cash against bill 0377 |
| D7 | Text from an unknown number | English | No customer matches: **says so** and asks who is paying |

## How SIE is used

Every model call goes through `vasool/sie_layer.py`, is timed, and is shown live in the UI's "Superlinked SIE trace". All models run on SIE Serverless.

| Job | SIE model | Where in code |
|---|---|---|
| Voice notes to text (Hindi, Malayalam with language hint) | `openai/whisper-large-v3-turbo` (`extract`, audio) | `SIE.transcribe` |
| Payment screenshots, handwritten slips to text | `lightonai/LightOnOCR-3-4B` (`extract`, images) | `SIE.ocr` |
| What is the customer saying (paid / promise / deduction / order / question) | `fastino/GLiNER2.5-Decide` (`extract`, choice schema) | `SIE.decide` |
| Typed fields: payer, amount, bill no., UTR, promised date, deduction reason | `fastino/gliner2-large-v1` (`extract`, output_schema) | `SIE.fields` |
| Shortlist customers for a messy payer reference | `Qwen/Qwen3-Embedding-4B` (`encode`, with instruction) | `matcher.match` |
| Decide the payer, with confidence and margin; abstain when unsure | `Qwen/Qwen3-Reranker-4B` (`score`, with instruction) | `matcher.match` |
| Check every outgoing WhatsApp reply | `Qwen/Qwen3Guard-Gen-4B` (`chat_completions`) | `SIE.guard` |

The frontier LLM (OpenAI, `VASOOL_MODEL`, default `gpt-6.2-astra`) only plans and writes: it calls tools (`match_payer`, `get_account`, `allocate_payment`, `check_order_policy`, `finish`) and never picks a customer or an amount itself. The credit rules are plain Python in `vasool/rules.py`, and they override the model.

## Safety

- **Never guess the payer.** Below the reranker score or margin threshold the agent must ask.
- **Rules beat the model.** If the LLM says "auto-allocate" but the rules say hold / ask / approve, the rules win and the override is logged in the reasons.
- **Every outgoing message is guard-checked** (Qwen3Guard). "Unsafe" is blocked; "Controversial" waits for a person to read it.
- **Money waits for a person.** Deductions, write-offs, credit releases and posting vouchers are approval items; approvals are an append-only log (`runs/approvals.jsonl`).
- Synthetic data only; no real customer data.

## Measured

80 labelled payer references from `data/eval/cases.jsonl` against 40 ledger customers. The references are bank narrations, UPI notes and WhatsApp names in Latin, Malayalam and Devanagari script, with truncations, misspellings, owner names and UPI handles. 10 of them are shops that are not customers. A case counts as right when the method picks the correct customer, or abstains when there is no customer. A **wrong pick** means money booked to someone else's account, which is the costly error.

| Method | Accuracy | Wrong picks | Abstains | Correct "no match" | Time per case |
|---|---|---|---|---|---|
| String matching (rapidfuzz token_set ≥ 0.80) | 86.3% | 2 (2.5%) | 22.5% | 9/10 | 0.2 ms |
| SIE `Qwen3-Embedding-4B` only | 82.5% | 2 (2.5%) | 25.0% | 8/10 | 62 ms |
| **SIE `Qwen3-Embedding-4B` + `Qwen3-Reranker-4B` (Vasool)** | **96.3%** | **0** | 16.3% | **10/10** | 444 ms |

"Abstains" counts the 10 correct no-matches. Vasool abstains on 3 real customers, and in those cases it asks the sender instead of guessing.

The reranker's probabilities crowd near 1.0, so the abstain rule uses a log-odds margin: logit(top) − logit(second) ≥ 3.0, with a top score of at least 0.5. `eval/results.json` holds every case and a threshold sweep. **Caveat:** the thresholds were tuned on this same set, and the set is synthetic (written to look like real HDFC/UPI narrations), so treat the numbers as a demo measurement, not a benchmark.

Reproduce: `.venv/bin/python -m eval.run_eval` (about 1 minute on SIE Serverless once models are warm).

## Closest existing product

**HighRadius Cash Application** reads remittances from emails, attachments and AP portals in 20+ languages and matches them to invoices inside SAP/NetSuite-scale ERPs. It does not take WhatsApp voice notes, photos of handwritten cash slips or Malayalam/Hinglish chat, it assumes a remittance names invoices, and it is priced for enterprise AR teams. Tally, Vyapar and Khatabook record what the clerk types and send reminders, but do not read or match anything. Vasool is built for the distributor whose remittance advice is a voice note.

## Run it

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements.txt
cp .env.example .env   # SIE_API_KEY (console.superlinked.com), OPENAI_API_KEY
.venv/bin/python scripts/make_data.py        # synthetic ledger, inbox, eval set (seeded)
.venv/bin/python scripts/run_demo.py         # run the 7 demo cases, writes results/*.json
.venv/bin/uvicorn vasool.server:app --port 8000   # open http://localhost:8000
.venv/bin/python -m eval.run_eval            # the numbers above
```

## Layout

```
vasool/sie_layer.py   every SIE call (timed, traced)
vasool/matcher.py     who paid: embed shortlist + rerank, thresholds, abstain
vasool/rules.py       allocation + credit rules (deterministic)
vasool/agent.py       perception -> LLM tool loop -> guard -> JSON
vasool/server.py      FastAPI + SSE stream for the UI
web/                  the clerk's screen
results/              saved output of every demo case (what the UI shows)
eval/run_eval.py      matching accuracy: string vs SIE embed vs SIE embed+rerank
scripts/run_demo.py   runs the demo cases into results/
scripts/make_data.py  synthetic Kerala distributor: 40 shops, ~150 invoices, voice notes, photos
```

MIT licensed.
