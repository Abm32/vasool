# Submission draft: Infer-a-Thon, Track 1 (Agentic Businesses in India)

**Project name:** Vasool
**Tagline:** Payments in, ledger right, in any language.
**Repo:** https://github.com/Abm32/vasool (MIT)
**Track:** 1. Agentic Businesses in India (own workflow)

## Short description (one paragraph)

Vasool is a collections agent for an Indian FMCG distributor. Shops pay by UPI, NEFT, cheque or cash, then say so on WhatsApp with a Hindi voice note, a GPay screenshot, a photo of a handwritten slip, or a Malayalam text. Nobody writes the bill number. Vasool reads all of it on Superlinked SIE (Whisper, LightOnOCR, GLiNER2, GLiNER2.5-Decide), works out who paid with Qwen3-Embedding + Qwen3-Reranker (with a confidence, or "not sure"), allocates the money under the distributor's credit rules, holds new orders for overdue accounts, writes a Tally-style receipt voucher, and drafts a reply in the sender's language. Qwen3Guard checks every reply. Anything that commits money waits for a person.

## The 4 lines

- **Workflow:** At an Indian FMCG distributor, an accounts clerk matches every incoming payment to the right shop and invoice by hand, chases the rest over WhatsApp, and decides whether a late payer gets more goods on credit.
- **Input:** WhatsApp voice notes, screenshots, photos of handwritten slips and text in Malayalam, Hindi, Hinglish and English, plus the bank's UPI/NEFT statement CSV.
- **Action:** Identifies the payer or says it can't, allocates to invoices by rule, holds or releases orders, writes a receipt voucher (JSON) and a reply in the sender's language. Guard-checked; money actions wait for approval.
- **Proof:** On 80 labelled payer references, the SIE matcher is right 96.3% of the time with zero wrong picks. String matching scores 86.3% with 2 wrong picks.

## How SIE is used

| Job | SIE model |
|---|---|
| Voice notes (Hindi, Malayalam) | openai/whisper-large-v3-turbo |
| Screenshots, handwritten slips | lightonai/LightOnOCR-3-4B |
| Intent (paid / promise / deduction / order / question) | fastino/GLiNER2.5-Decide |
| Fields (amount, bill no., UTR, promise date) | fastino/gliner2-large-v1 |
| Payer shortlist | Qwen/Qwen3-Embedding-4B |
| Payer decision + confidence | Qwen/Qwen3-Reranker-4B |
| Outbound guard | Qwen/Qwen3Guard-Gen-4B |

The LLM (OpenAI) plans tool calls and writes replies. It never picks the customer or the amount, and the rules in `vasool/rules.py` override it.

## Closest existing product

HighRadius Cash Application matches remittances to invoices for enterprise ERPs. It assumes a remittance that names invoices, and it does not take WhatsApp voice notes, handwritten slips or Malayalam chat. Tally, Vyapar and Khatabook record what the clerk types but read and match nothing.

## Demo video script (about 3 minutes)

Before recording, warm the SIE models: run `.venv/bin/python scripts/run_demo.py` once and record within 10 minutes.

1. **0:00 Problem (15 s).** "A distributor in Kozhikode gets payments as Hindi voice notes, GPay screenshots and bank lines like SRI MURUGAN TRDRS. Nobody writes the bill number."
2. **0:15 D1, bank statement (25 s).** Click HDFC statement, then Re-run. Show the SIE trace: embed and rerank per row. Point at SRI MURUGAN TRDRS matched to Sree Murugan Traders, and the 2 unknown payers sent to a person. *(messy ref matched)*
3. **0:40 D2, Hindi voice note (25 s).** Play the audio, Re-run. Whisper transcript appears in the trace. ₹12,000 is applied to the oldest bill first, the promise of ₹8,000 by Saturday is recorded, and the reply is in Hindi.
4. **1:05 D3, screenshot (20 s).** OCR reads ₹4,850, which matches two open bills. Vasool **asks which bill** instead of guessing. *(unclear case)*
5. **1:25 D5, Malayalam voice note (25 s).** Pays ₹5,000 and orders 30 bags of atta. One bill is 64 days overdue, so the **order is held by rule** and the reply is in Malayalam. *(held by rule)*
6. **1:50 D4, Malayalam text + screenshot (20 s).** A ₹500 deduction for damaged biscuits. Click **Approve** in Human approval, then show the Approvals log. *(money waits for a person)*
7. **2:10 D6 and D7 (20 s).** Handwritten slip read by LightOnOCR. Unknown number: "no match", and it asks who is paying.
8. **2:30 Proof (20 s).** Eval tab: 96.3% with zero wrong picks, against 86.3% for string matching. Open "Structured output (JSON)" to show the receipt voucher.
9. **2:50 Close (10 s).** "Every SIE call is in the trace. Rules beat the model. Money waits for a person."

Coverage: 7 cases, 4 formats (CSV, voice, image, text), 3 languages (Malayalam, Hindi, English).
