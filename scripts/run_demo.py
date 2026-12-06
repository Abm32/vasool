"""Run demo cases end to end and save each result to results/<case>.json (what the UI shows).

Run: .venv/bin/python scripts/run_demo.py [case_id ...]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vasool.agent import run_case  # noqa: E402
from vasool.server import INBOX, RESULTS  # noqa: E402

ids = sys.argv[1:] or sorted(d.name for d in INBOX.iterdir() if d.name.startswith("D"))
for cid in ids:
    res = run_case(INBOX / cid)
    (RESULTS / f"{cid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    d = res["decision"]
    print(f"{cid:36s} {d['action']:18s} {res.get('seconds', '?')}s  sie_calls={len(res.get('sie_calls', []))}")
    print("   ", " | ".join(d["reasons"])[:400])
    for e in res.get("inputs", []):
        if e.get("text") and e["kind"] != "text":
            print(f"    {e['kind']}: {e['text'][:200]!r}")
    if res.get("reply"):
        r = res["reply"]
        print("    reply:", r["text"][:220], "| guard:", r["guard"]["verdict"], "| send:", r["send"])
    if res.get("summary"):
        print("    summary:", res["summary"])
