"""Synthetic books, inbox and eval set for Malabar Fresh Distributors, Kozhikode. Seeded, reproducible.

Run: .venv/bin/python scripts/make_data.py
Writes data/ledger.json, data/bank/*.csv, data/inbox/D*/, data/eval/cases.jsonl. Needs network for edge-tts voices.
"""

from __future__ import annotations

import asyncio
import csv
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFilter, ImageFont

random.seed(7)
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = date(2026, 12, 6)
FONT = "/usr/share/fonts/TTF/NotoSans-Regular.ttf"
FONT_ML = "/usr/share/fonts/TTF/NotoSansMalayalam-Regular.ttf"
FONT_HAND = "/usr/share/fonts/urw-base35/Z003-MediumItalic.otf"

# id, name, owner, city, lang, segment, limit, terms, extra aliases, ml/hi script name
C = [
    ("C001", "Sree Murugan Traders", "Murugan K", "Feroke", "ml", "kirana", 60000, 21, ["murugan feroke", "sri murugan trdrs"], "ശ്രീ മുരുകൻ ട്രേഡേഴ്സ്"),
    ("C002", "Murugan Hotel", "Rajan P", "Kannur", "ml", "hotel", 40000, 15, ["hotel murugan kannur"], "മുരുകൻ ഹോട്ടൽ"),
    ("C003", "Fathima Bakery", "Abdul Rasheed", "Kondotty", "ml", "bakery", 50000, 21, ["fathima bakes", "fathimma bakery"], "ഫാത്തിമ ബേക്കറി"),
    ("C004", "Fathima Stores", "Fathima Beevi", "Tirur", "ml", "kirana", 30000, 21, ["fathima store tirur"], "ഫാത്തിമ സ്റ്റോഴ്സ്"),
    ("C005", "Raju General Store", "Raju Prasad", "Kondotty", "hi", "kirana", 40000, 30, ["raju store", "raju bhai kondotty"], "राजू जनरल स्टोर"),
    ("C006", "KPM Stores", "Kunhimoideen P M", "Kuttippuram", "ml", "kirana", 45000, 21, ["k p m stores", "kpm kuttippuram"], "കെ.പി.എം സ്റ്റോഴ്സ്"),
    ("C007", "KPN Traders", "Narayanan K P", "Thalassery", "ml", "wholesale", 80000, 30, ["k p n traders"], "കെ.പി.എൻ ട്രേഡേഴ്സ്"),
    ("C008", "Thaj Hotel", "Sainudheen", "Kozhikode", "ml", "hotel", 35000, 15, ["taj hotel calicut", "thaj restaurant"], "താജ് ഹോട്ടൽ"),
    ("C009", "Ponnus Supermarket", "Shaji Ponnan", "Vadakara", "ml", "supermarket", 90000, 30, ["ponnu's super market", "ponnus vadakara"], "പൊന്നൂസ് സൂപ്പർമാർക്കറ്റ്"),
    ("C010", "Al Ameen Hypermarket", "Mohammed Ali", "Malappuram", "ml", "supermarket", 150000, 30, ["al-ameen hyper", "alameen mpm"], "അൽ അമീൻ ഹൈപ്പർമാർക്കറ്റ്"),
    ("C011", "New India Bakery", "Joseph Mathew", "Kalpetta", "ml", "bakery", 40000, 21, ["new india bakers wayanad"], "ന്യൂ ഇന്ത്യ ബേക്കറി"),
    ("C012", "Sharma Kirana", "Deepak Sharma", "Kozhikode", "hi", "kirana", 30000, 21, ["sharma kirana store", "deepak sharma"], "शर्मा किराना"),
    ("C013", "Bismi Stores", "Hamza", "Kunnamangalam", "ml", "kirana", 35000, 21, ["bismi store kmgm"], "ബിസ്മി സ്റ്റോഴ്സ്"),
    ("C014", "Lakshmi Provision Store", "Suresh Babu", "Koyilandy", "ml", "kirana", 30000, 21, ["lakshmi provisions"], "ലക്ഷ്മി പ്രൊവിഷൻ സ്റ്റോർ"),
    ("C015", "Gupta Traders", "Ramesh Gupta", "Perinthalmanna", "hi", "wholesale", 70000, 30, ["gupta trading co"], "गुप्ता ट्रेडर्स"),
    ("C016", "Hotel Paragon", "Sumesh", "Kozhikode", "ml", "hotel", 60000, 15, ["paragon restaurant"], "ഹോട്ടൽ പാരഗൺ"),
    ("C017", "Malabar Mart", "Faisal", "Manjeri", "ml", "supermarket", 80000, 30, ["malabar mart manjeri"], "മലബാർ മാർട്ട്"),
    ("C018", "Krishna Bakery", "Unnikrishnan", "Thrissur Road Kozhikode", "ml", "bakery", 30000, 21, ["krishna bakers"], "കൃഷ്ണ ബേക്കറി"),
    ("C019", "Yadav Fancy Store", "Sunil Yadav", "Tirur", "hi", "kirana", 20000, 21, ["yadav store"], "यादव फैंसी स्टोर"),
    ("C020", "Safa Supermarket", "Abdul Salam", "Kottakkal", "ml", "supermarket", 90000, 30, ["safa super kottakkal"], "സഫ സൂപ്പർമാർക്കറ്റ്"),
    ("C021", "Annapoorna Stores", "Venugopal", "Kannur", "ml", "kirana", 35000, 21, ["annapurna store"], "അന്നപൂർണ്ണ സ്റ്റോഴ്സ്"),
    ("C022", "Kumar Traders", "Anil Kumar", "Kozhikode", "hi", "wholesale", 60000, 30, ["kumar trading"], "कुमार ट्रेडर्स"),
    ("C023", "Zam Zam Bakery", "Musthafa", "Kondotty", "ml", "bakery", 40000, 21, ["zamzam bakers"], "സംസം ബേക്കറി"),
    ("C024", "Thomas & Sons", "Thomas Varghese", "Sulthan Bathery", "en", "wholesale", 70000, 30, ["thomas and sons", "thomas sons sbt"], None),
    ("C025", "Green Valley Resort", "Anita Menon", "Vythiri", "en", "hotel", 100000, 30, ["green valley vythiri"], None),
    ("C026", "Sree Durga Stores", "Prakashan", "Payyoli", "ml", "kirana", 30000, 21, ["durga store payyoli"], "ശ്രീ ദുർഗ്ഗ സ്റ്റോഴ്സ്"),
    ("C027", "Pandian Stores", "Selvam Pandian", "Palakkad", "ta", "kirana", 40000, 21, ["pandiyan store"], "பாண்டியன் ஸ்டோர்ஸ்"),
    ("C028", "Noor Hotel", "Noorudheen", "Tirurangadi", "ml", "hotel", 30000, 15, ["noor restaurant"], "നൂർ ഹോട്ടൽ"),
    ("C029", "Singh Dhaba Kerala", "Harpreet Singh", "Ramanattukara", "hi", "hotel", 40000, 15, ["singh dhaba"], "सिंह ढाबा"),
    ("C030", "City Mart", "Rahul Nair", "Kozhikode", "en", "supermarket", 120000, 30, ["citymart calicut"], None),
    ("C031", "Ammu Stores", "Saraswathi", "Mukkam", "ml", "kirana", 20000, 21, ["ammu store mukkam"], "അമ്മു സ്റ്റോഴ്സ്"),
    ("C032", "Bharath Bakery", "Sreejith", "Vadakara", "ml", "bakery", 30000, 21, ["bharat bakery"], "ഭാരത് ബേക്കറി"),
    ("C033", "Mishra Kirana", "Ajay Mishra", "Kondotty", "hi", "kirana", 25000, 21, ["mishra general"], "मिश्रा किराना"),
    ("C034", "Peekay Agencies", "P K Hameed", "Malappuram", "ml", "wholesale", 100000, 30, ["p k agencies", "pk agencies"], "പീക്കേ ഏജൻസീസ്"),
    ("C035", "Sea Shell Restaurant", "Jaison", "Beypore", "en", "hotel", 50000, 15, ["seashell beypore"], None),
    ("C036", "Kairali Stores", "Gopalan", "Kasaragod", "ml", "kirana", 30000, 21, ["kairali store ksd"], "കൈരളി സ്റ്റോഴ്സ്"),
    ("C037", "Thangam Supermarket", "Muthu", "Palakkad", "ta", "supermarket", 70000, 30, ["thangam super"], "தங்கம் சூப்பர் மார்க்கெட்"),
    ("C038", "Rahmath Hotel", "Rahmathulla", "Kozhikode", "ml", "hotel", 40000, 15, ["rahmath restaurant"], "റഹ്മത്ത് ഹോട്ടൽ"),
    ("C039", "Vijaya Stores", "Vijayan", "Feroke", "ml", "kirana", 30000, 21, ["vijaya store feroke"], "വിജയ സ്റ്റോഴ്സ്"),
    ("C040", "Murali Traders", "Murali Das", "Feroke", "ml", "wholesale", 60000, 30, ["murali trading feroke"], "മുരളി ട്രേഡേഴ്സ്"),
]
BANKS = ["SBIN", "HDFC", "FDRL", "CSBK", "KSBK", "UTIB", "ICIC", "SIBL"]
PSP = ["okaxis", "oksbi", "okhdfcbank", "ybl", "paytm", "ibl"]
ITEMS = [("ATTA10", "Aashirvaad Atta 10kg", 455), ("RICE25", "Matta Rice 25kg", 1250), ("OIL1L", "Coconut Oil 1L x12", 2460),
         ("MAGGI", "Maggi 70g x96 carton", 1150), ("PGLUC", "Parle-G 800g x12", 960), ("SUGAR", "Sugar 50kg", 2150),
         ("TEA1K", "Kannan Devan Tea 1kg", 420), ("SOAP", "Lifebuoy 125g x48", 1580), ("BRITB", "Britannia Good Day x48", 1150),
         ("DAL", "Toor Dal 30kg", 3900)]
DEMO_INV = {}  # number -> fixed invoice (customer, date, amount)


def trunc_upper(name: str) -> str:
    words = name.upper().replace("&", "AND").split()
    abbrev = {"TRADERS": "TRDRS", "STORES": "STRS", "STORE": "STR", "SUPERMARKET": "SUPERMKT", "GENERAL": "GENL",
              "BAKERY": "BAKRY", "HYPERMARKET": "HYPERMKT", "RESTAURANT": "RESTRNT", "AGENCIES": "AGNCS", "PROVISION": "PROVSN"}
    s = " ".join(abbrev.get(w, w) for w in words)
    return s[:20].rstrip()


def customers() -> list[dict]:
    out = []
    for i, (cid, name, owner, city, lang, seg, limit, terms, aliases, script) in enumerate(C):
        first = name.split()[0].lower().replace("&", "")
        vpa = f"{first}{random.choice(['', '.', '_'])}{random.choice(['store', 'trd', city[:3].lower(), str(random.randint(10, 99))])}@{random.choice(PSP)}"
        out.append({
            "id": cid, "name": name, "owner": owner, "city": city, "language": lang, "segment": seg,
            "phone": f"+91 9{random.randint(100000000, 999999999)}", "credit_limit": limit, "terms_days": terms,
            "aliases": aliases + ([script] if script else []),
            "bank_names": [trunc_upper(name), owner.upper()],
            "upi_vpas": [vpa], "notes": "",
        })
    return out


def make_invoices(cs: list[dict]) -> tuple[list[dict], list[dict]]:
    by = {c["id"]: c for c in cs}
    fixed = {  # number: (customer, invoice date, amount, balance)  -- the demo cases depend on these
        377: ("C008", date(2026, 11, 24), 7500.00, 7500.00),      # D6 Thaj Hotel cash slip
        398: ("C006", date(2026, 11, 20), 14260.00, 14260.00),    # D4 KPM short pay 500
        402: ("C005", date(2026, 10, 28), 8450.00, 8450.00),      # D2 Raju oldest
        433: ("C005", date(2026, 11, 26), 11550.00, 11550.00),    # D2 Raju newer
        415: ("C003", date(2026, 11, 21), 4850.00, 4850.00),      # D3 Fathima two equal bills
        429: ("C003", date(2026, 11, 25), 4850.00, 4850.00),
        421: ("C001", date(2026, 11, 22), 18640.50, 18640.50),    # D1 Sree Murugan exact
        298: ("C009", date(2026, 9, 3), 38420.00, 23420.00),     # D5 Ponnus 64 days overdue
        356: ("C009", date(2026, 10, 30), 41880.00, 41880.00),
        441: ("C009", date(2026, 11, 28), 22350.00, 22350.00),
    }
    invs, pays, n = [], [], 101
    start = date(2026, 9, 1)
    for c in cs:
        for _ in range(random.randint(2, 4)):
            while n in fixed:
                n += 1
            d = start + timedelta(days=random.randint(0, 95))
            n += 1
            invs.append(_inv(n - 1, c, d, round(random.uniform(1200, 30000), 2)))
    for num, (cid, d, amt, bal) in fixed.items():
        inv = _inv(num, by[cid], d, amt)
        inv["balance"] = bal
        inv["status"] = "open" if bal == amt else "partial"
        inv["_fixed"] = True
        invs.append(inv)
    invs.sort(key=lambda i: i["id"])
    # settle older random invoices so books look lived-in; keep the demo customers controlled
    late = {"C009": 45, "C028": 40, "C029": 38}
    for i in invs:
        if i.get("_fixed"):
            continue
        c = by[i["customer_id"]]
        due = date.fromisoformat(i["due_date"])
        days_late = late.get(c["id"], random.choice([0, 0, 2, 5, 9, 14]))
        paid_on = due + timedelta(days=days_late)
        if c["id"] in ("C001", "C003", "C005", "C006", "C008", "C009"):
            paid_on = min(paid_on, TODAY - timedelta(days=3))  # demo customers: only fixed bills stay open
        if paid_on < TODAY - timedelta(days=1) or c["id"] in ("C001", "C003", "C005", "C006", "C008"):
            i["balance"], i["status"] = 0.0, "paid"
            pays.append({"id": f"P{len(pays) + 1:04d}", "customer_id": c["id"], "date": min(paid_on, TODAY).isoformat(),
                         "amount": i["amount"], "mode": random.choice(["UPI", "UPI", "UPI", "NEFT", "CHEQUE", "CASH"]),
                         "ref": str(random.randint(10**11, 10**12 - 1)), "applied_to": [i["id"]],
                         "days_late": max(0, (min(paid_on, TODAY) - due).days)})
    # chronic lateness and over-limit stories
    for cid in ("C028", "C029"):
        old = _inv(n, by[cid], date(2026, 9, 5), round(random.uniform(15000, 26000), 2)); n += 1
        invs.append(old)
    for i in invs:
        i.pop("_fixed", None)
    by["C009"]["notes"] = "Pays late; 2 bounced cheques in 2026. Owner promises often, pays partly."
    by["C028"]["notes"] = "Slow payer since monsoon."
    return invs, pays


def _inv(num: int, c: dict, d: date, amount: float) -> dict:
    lines, left = [], amount
    for sku, name, rate in random.sample(ITEMS, 3):
        q = max(1, int(left / 3 / rate))
        lines.append({"sku": sku, "name": name, "qty": q, "rate": rate})
    return {"id": f"MFD/26-27/{num:04d}", "customer_id": c["id"], "date": d.isoformat(),
            "due_date": (d + timedelta(days=c["terms_days"])).isoformat(), "amount": amount, "balance": amount,
            "status": "open", "items": lines}


# --- bank statement ---------------------------------------------------------------------------

def narration(c: dict, mode: str, note: str = "") -> tuple[str, str]:
    ref = str(random.randint(10**11, 10**12 - 1))
    who = random.choice(c["bank_names"][:1] * 3 + c["bank_names"][1:])
    if mode == "UPI":
        return f"UPI/CR/{ref}/{who}/{random.choice(BANKS)}/{c['upi_vpas'][0]}/{note or 'Payment'}", ref
    if mode == "NEFT":
        return f"NEFT CR-{random.choice(BANKS)}0{random.randint(100000, 999999)}-{who}-MALABAR FRESH DISTRIBUTORS-{ref}", ref
    return f"CHQ DEP {random.randint(100000, 999999)} {who} CLG", ref


def bank_csv(cs, invs) -> list[dict]:
    by = {c["id"]: c for c in cs}
    open_by = {}
    for i in invs:
        if i["balance"] > 0:
            open_by.setdefault(i["customer_id"], []).append(i)
    rows, bal = [], 1842310.55
    murugan = next(i for i in invs if i["id"].endswith("0421"))
    nar, ref = narration(by["C001"], "UPI")
    nar = nar.replace(nar.split("/")[3], "SRI MURUGAN TRDRS")
    rows.append(("2026-12-06", nar, ref, murugan["balance"]))
    skip = {"C001", "C003", "C005", "C006", "C008", "C009"}
    pool = [cid for cid in open_by if cid not in skip]
    random.shuffle(pool)
    for k, cid in enumerate(pool[:18]):
        inv = sorted(open_by[cid], key=lambda i: i["date"])
        mode = random.choice(["UPI", "UPI", "UPI", "NEFT", "CHEQUE"])
        if k % 6 == 1 and len(inv) > 1:
            amt = round(inv[0]["balance"] + inv[1]["balance"], 2)
        elif k % 6 == 3:
            amt = float(round(inv[0]["balance"] * random.uniform(0.3, 0.7), -2))
        else:
            amt = inv[0]["balance"]
        nar, ref = narration(by[cid], mode, random.choice(["Payment", "bill", "MFD", "goods", ""]) or "Payment")
        rows.append((random.choice(["2026-12-05", "2026-12-06"]), nar, ref, amt))
    rows.append(("2026-12-06", "UPI/CR/634598120044/SHIBU K/FDRL/shibuk1987@oksbi/sent", "634598120044", 3200.00))
    rows.append(("2026-12-05", "UPI/CR/634577710231/ANEESH T/SBIN/aneesh.t@ybl/Payment", "634577710231", 1750.00))
    random.shuffle(rows)
    out = []
    for d, n, r, amt in sorted(rows, key=lambda x: x[0]):
        bal = round(bal + amt, 2)
        out.append({"date": d, "narration": n, "ref_no": r, "credit": f"{amt:.2f}", "debit": "", "balance": f"{bal:.2f}"})
    bal = round(bal - 12500, 2)
    out.append({"date": "2026-12-06", "narration": "NEFT DR-KLM FOODS PVT LTD-SUPPLIER PAYMENT", "ref_no": "N3401229817",
                "credit": "", "debit": "12500.00", "balance": f"{bal:.2f}"})
    return out


# --- images -----------------------------------------------------------------------------------

def receipt_png(path: Path, amount: float, payer: str, ref: str, when: str, note: str = "") -> None:
    W, H = 720, 1280
    im = Image.new("RGB", (W, H), (246, 247, 249))
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(FONT, s)  # noqa: E731
    d.rectangle([0, 0, W, 90], fill=(255, 255, 255))
    d.text((32, 28), "9:41", font=f(26), fill=(30, 30, 30))
    d.ellipse([W / 2 - 70, 170, W / 2 + 70, 310], fill=(22, 163, 74))
    d.line([(W / 2 - 35, 240), (W / 2 - 8, 268), (W / 2 + 40, 212)], fill="white", width=12)
    d.text((W / 2, 360), "Payment Successful", font=f(40), fill=(20, 20, 20), anchor="mm")
    d.text((W / 2, 450), f"₹{amount:,.2f}", font=f(72), fill=(20, 20, 20), anchor="mm")
    d.rounded_rectangle([40, 540, W - 40, 1060], 24, fill="white")
    rows = [("To", "Malabar Fresh Distributors"), ("", "malabarfresh@okhdfcbank"), ("From", payer),
            ("UPI Ref No.", ref), ("Date", when)] + ([("Note", note)] if note else [])
    y = 580
    for k, v in rows:
        d.text((70, y), k, font=f(26), fill=(110, 110, 110))
        d.text((W - 70, y), v, font=f(28), fill=(20, 20, 20), anchor="ra")
        y += 76
    im.save(path)


def chit_png(path: Path) -> None:
    W, H = 900, 640
    im = Image.new("RGB", (W, H), (238, 232, 214))
    noise = Image.effect_noise((W, H), 18).convert("RGB")
    im = Image.blend(im, noise, 0.08)
    d = ImageDraw.Draw(im)
    for y in range(120, H, 62):
        d.line([(30, y), (W - 30, y)], fill=(170, 190, 215), width=2)
    d.text((40, 30), "Malabar Fresh Distributors  -  Collection slip", font=ImageFont.truetype(FONT, 26), fill=(60, 60, 90))
    hand = ImageFont.truetype(FONT_HAND, 54)
    ink = (25, 35, 110)
    lines = [("Party : Thaj Hotel, Kozhikode", hand), ("Bill no : 0377", hand), ("Cash recd : Rs 7,500 /-", hand),
             ("Date : 05/12/26      by Sajeer", hand)]
    y = 140
    for t, fnt in lines:
        d.text((60 + random.randint(-6, 6), y), t, font=fnt, fill=ink)
        y += 92
    d.text((60, y + 4), "പണം കിട്ടി", font=ImageFont.truetype(FONT_ML, 40), fill=ink)
    im = im.rotate(-2.2, expand=True, fillcolor=(90, 80, 70)).filter(ImageFilter.GaussianBlur(0.6))
    im.save(path)


# --- voice ------------------------------------------------------------------------------------

async def tts(text: str, voice: str, path: Path) -> None:
    await edge_tts.Communicate(text, voice, rate="-5%").save(str(path))


# --- inbox ------------------------------------------------------------------------------------

def write_case(cid: str, msg: dict, files: dict[str, object] | None = None) -> Path:
    d = DATA / "inbox" / cid
    d.mkdir(parents=True, exist_ok=True)
    msg = {"case_id": cid, "channel": "whatsapp", **msg}
    (d / "message.json").write_text(json.dumps(msg, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def inbox(cs, invs, bank_rows) -> list[dict]:
    by = {c["id"]: c for c in cs}
    shutil.rmtree(DATA / "inbox", ignore_errors=True)
    demo = []

    d = write_case("D1_bank_messy_match", {"from_phone": None, "from_name_as_saved": "HDFC statement (accounts)",
                   "received_at": "2026-12-06T18:05:00", "text": "Today's bank statement export",
                   "attachments": [{"type": "csv", "path": "statement_2026-12-06.csv"}]})
    shutil.copy(DATA / "bank" / "statement_2026-12-06.csv", d)
    demo.append(("D1_bank_messy_match", "Bank CSV", "en", "auto_allocate (SRI MURUGAN TRDRS -> C001)", "C001"))

    d = write_case("D2_voice_hindi_promise", {"from_phone": by["C005"]["phone"], "from_name_as_saved": "Raju Kondotty",
                   "received_at": "2026-12-06T10:12:00", "text": None,
                   "attachments": [{"type": "audio", "path": "voice_raju.mp3"}]})
    asyncio.run(tts("Namaste bhaiya, Raju General Store, Kondotty se bol raha hoon. Aaj subah GPay se baarah hazaar rupaye bheje hain. "
                    "Baaki aath hazaar shanivaar tak de doonga.", "hi-IN-MadhurNeural", d / "voice_raju.mp3"))
    demo.append(("D2_voice_hindi_promise", "Voice note", "hi", "auto_allocate FIFO + promise to pay 8,000 by Sat", "C005"))

    d = write_case("D3_image_ambiguous_amount", {"from_phone": by["C003"]["phone"], "from_name_as_saved": "Fathima Bakery Rasheed",
                   "received_at": "2026-12-06T11:40:00", "text": "payment done",
                   "attachments": [{"type": "image", "path": "upi_receipt.png"}]})
    receipt_png(d / "upi_receipt.png", 4850.00, "FATHIMA BAKERY", "634519870012", "06 Dec 2026, 11:38 AM")
    demo.append(("D3_image_ambiguous_amount", "Screenshot", "en", "ask_clarification (2 bills of 4,850)", "C003"))

    d = write_case("D4_malayalam_text_short_pay", {"from_phone": by["C006"]["phone"], "from_name_as_saved": "KPM Kuttippuram",
                   "received_at": "2026-12-06T12:55:00",
                   "text": "ബിൽ നമ്പർ 0398 ന്റെ പൈസ ഇട്ടിട്ടുണ്ട്. 500 രൂപ കുറച്ചിട്ടുണ്ട്, കഴിഞ്ഞ ലോഡിലെ ബിസ്കറ്റ് പെട്ടി പൊട്ടിയിരുന്നു.",
                   "attachments": [{"type": "image", "path": "upi_receipt.png"}]})
    receipt_png(d / "upi_receipt.png", 13760.00, "K P M STORES", "634522318840", "06 Dec 2026, 12:51 PM", "bill 398")
    demo.append(("D4_malayalam_text_short_pay", "Text + screenshot", "ml", "needs_approval (₹500 damage deduction)", "C006"))

    d = write_case("D5_malayalam_voice_overdue_order", {"from_phone": by["C009"]["phone"], "from_name_as_saved": "Ponnus Shaji",
                   "received_at": "2026-12-06T16:20:00", "text": None,
                   "attachments": [{"type": "audio", "path": "voice_ponnus.mp3"}]})
    asyncio.run(tts("നമസ്കാരം, പൊന്നൂസ് സൂപ്പർമാർക്കറ്റിൽ നിന്ന് ഷാജിയാണ്. ഇന്ന് അയ്യായിരം രൂപ ഗൂഗിൾ പേ ചെയ്തിട്ടുണ്ട്. "
                    "നാളെ മുപ്പത് ചാക്ക് ആട്ടയും പത്ത് കാർട്ടൺ മാഗിയും അയക്കണം.", "ml-IN-MidhunNeural", d / "voice_ponnus.mp3"))
    demo.append(("D5_malayalam_voice_overdue_order", "Voice note", "ml", "hold_by_rule (bill 0298 is 64 days overdue)", "C009"))

    d = write_case("D6_handwritten_chit", {"from_phone": "+91 9447001234", "from_name_as_saved": "Sajeer (salesman)",
                   "received_at": "2026-12-05T19:02:00", "text": "Thaj cash collection",
                   "attachments": [{"type": "image", "path": "collection_slip.png"}]})
    chit_png(d / "collection_slip.png")
    demo.append(("D6_handwritten_chit", "Handwritten slip photo", "en+ml", "auto_allocate (cash 7,500 against 0377)", "C008"))

    write_case("D7_unknown_payer", {"from_phone": "+91 9895012345", "from_name_as_saved": None,
               "received_at": "2026-12-06T17:45:00", "text": "sent 3200 for last week order pls check", "attachments": []})
    demo.append(("D7_unknown_payer", "Text", "en", "no_match (asks who is paying)", None))
    return demo


# --- eval -------------------------------------------------------------------------------------

def eval_cases(cs) -> list[dict]:
    rows = []
    def add(kind, lang, text, gold, notes=""):
        rows.append({"case_id": f"E{len(rows) + 1:03d}", "input_kind": kind, "language": lang, "text_or_narration": text,
                     "gold_customer_id": gold, "gold_invoice_ids": [], "gold_action": "auto_allocate" if gold else "no_match",
                     "notes": notes})
    picks = random.sample(cs, 30)
    for c in picks:  # bank narrations
        mode = random.choice(["UPI", "UPI", "NEFT", "CHEQUE"])
        n, _ = narration(c, mode)
        add("bank_narration", "en", n, c["id"], mode)
    manglish = ["njan {o} aanu, {s} ninnu. {a} ayachittund", "{s} il ninnu {a} gpay cheythu", "{o} {city} - {a} transfer cheythitund",
                "bill paisa ittu, {s}, {a}"]
    hinglish = ["bhai {s} se {a} bheja hai", "{o} bol raha hoon, {a} GPay kiya", "{s} {city} wala, {a} transfer kar diya"]
    english = ["Hi, {s} here, paid {a} today", "{o} from {s}, transferred {a}", "payment {a} done - {s} {city}"]
    for c in random.sample(cs, 30):
        short = random.choice([c["name"], c["aliases"][0], c["name"].split()[0] + " " + c["city"]])
        a = f"{random.randint(2, 40) * 500}"
        if c["language"] == "ml" and random.random() < 0.4:
            script = next((x for x in c["aliases"] if any("ഀ" <= ch <= "ൿ" for ch in x)), c["name"])
            add("whatsapp_text", "ml", f"{script} നിന്ന് {a} രൂപ അയച്ചിട്ടുണ്ട്", c["id"], "Malayalam script")
        elif c["language"] == "hi" and random.random() < 0.4:
            script = next((x for x in c["aliases"] if any("ऀ" <= ch <= "ॿ" for ch in x)), c["name"])
            add("whatsapp_text", "hi", f"{script} से {a} रुपये भेजे हैं", c["id"], "Devanagari")
        else:
            pool = manglish if c["language"] == "ml" else hinglish if c["language"] == "hi" else english
            lang = {"ml": "manglish", "hi": "hinglish"}.get(c["language"], "en")
            add("whatsapp_text", lang, random.choice(pool).format(o=c["owner"].split()[0], s=short, a=a, city=c["city"]), c["id"])
    # confusable pairs, owner-only, vpa-only
    hard = [("bank_narration", "en", "UPI/CR/634512000111/FATHIMA STRS/SBIN/x@oksbi/Payment", "C004", "confusable Fathima"),
            ("whatsapp_text", "manglish", "fathima bakery kondotty ninnu rasheed, 4850 ayachu", "C003", "confusable Fathima"),
            ("bank_narration", "en", "NEFT CR-FDRL0001234-K P N TRADERS-MALABAR FRESH-998812", "C007", "KPN vs KPM"),
            ("whatsapp_text", "en", "KPM kuttippuram here, paid 13760", "C006", "KPN vs KPM"),
            ("whatsapp_text", "manglish", "murugan hotel kannur, rajan aanu, 6000 ittu", "C002", "Murugan hotel vs traders"),
            ("bank_narration", "en", "UPI/CR/634511110000/MURUGAN K/SBIN/murugan@okaxis/bill", "C001", "owner name only"),
            ("whatsapp_text", "en", "This is Shaji, Ponnus Vadakara. Sent 5000.", "C009", "owner + city"),
            ("bank_narration", "en", "UPI/CR/634510000999/RAJU PRASAD/SBIN/rajuprasad@ybl/Payment", "C005", "owner name only"),
            ("whatsapp_text", "hinglish", "Harpreet bol raha, dhaba ka 4000 bheja", "C029", "owner + segment"),
            ("whatsapp_text", "en", "Taj hotel calicut cash 7500 given to Sajeer", "C008", "spelling Taj/Thaj")]
    for h in hard:
        add(h[0], h[1], h[2], h[3], h[4])
    unknown = [("bank_narration", "en", "UPI/CR/634598120044/SHIBU K/FDRL/shibuk1987@oksbi/sent"),
               ("bank_narration", "en", "UPI/CR/634577710231/ANEESH T/SBIN/aneesh.t@ybl/Payment"),
               ("whatsapp_text", "en", "sent 3200 for last week order pls check"),
               ("whatsapp_text", "manglish", "Suhail aanu, Nadapuram Fresh Mart, 2500 ayachu"),
               ("bank_narration", "en", "NEFT CR-ICIC0005521-ROYAL CATERERS-MALABAR FRESH-771203"),
               ("whatsapp_text", "hinglish", "Verma ji ka 6000 bhej diya hai"),
               ("bank_narration", "en", "CHQ DEP 552019 SUNRISE BAKERS CLG"),
               ("whatsapp_text", "ml", "അനുഗ്രഹ സ്റ്റോഴ്സ് നിന്ന് 3000 അയച്ചു"),
               ("bank_narration", "en", "UPI/CR/634590001122/MURUGESAN S/KSBK/murugesan@paytm/Payment"),
               ("whatsapp_text", "en", "Paid 1800, Kumar Bakery Kannur")]
    for u in unknown:
        add(u[0], u[1], u[2], None, "not a customer")
    return rows


def main() -> None:
    for sub in ("bank", "eval", "cache"):
        (DATA / sub).mkdir(parents=True, exist_ok=True)
    cs = customers()
    invs, pays = make_invoices(cs)
    books = {"company": {"name": "Malabar Fresh Distributors", "city": "Kozhikode, Kerala", "gstin": "32ABCDM1234F1Z5 (synthetic)"},
             "customers": cs, "invoices": invs, "payments": pays}
    (DATA / "ledger.json").write_text(json.dumps(books, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = bank_csv(cs, invs)
    with (DATA / "bank" / "statement_2026-12-06.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "narration", "ref_no", "credit", "debit", "balance"])
        w.writeheader()
        w.writerows(rows)
    demo = inbox(cs, invs, rows)
    ev = eval_cases(cs)
    (DATA / "eval" / "cases.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ev) + "\n", encoding="utf-8")
    ids = {c["id"] for c in cs}
    assert all(r["gold_customer_id"] in ids or r["gold_customer_id"] is None for r in ev)
    md = ["# Data (synthetic, seeded)", "", "Generated by `scripts/make_data.py` (random.seed(7)). No real customers.", "",
          "| Case | Input | Language | Expected | Customer |", "|---|---|---|---|---|"]
    md += [f"| {a} | {b} | {c} | {d} | {e or '-'} |" for a, b, c, d, e in demo]
    md += ["", f"Ledger: {len(cs)} customers, {len(invs)} invoices ({sum(i['balance'] > 0 for i in invs)} open), {len(pays)} past payments.",
           f"Bank statement: {len(rows)} rows. Eval: {len(ev)} labelled payer references ({sum(r['gold_customer_id'] is None for r in ev)} non-customers)."]
    (DATA / "README.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
