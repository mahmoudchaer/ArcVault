"""Send the 5 given samples through the live pipeline.

Each sample is POSTed to the n8n webhook as a normal (non-eval) request, so the
workflow appends one row per sample to the Records tab of the Google Sheet
(deliverable 4.2). This script only prints a summary of what was routed where.

  python3 scripts/run_samples.py                    # default provider/model from config.json
  python3 scripts/run_samples.py --provider gemini --model gemini-3.1-flash-lite
"""

import argparse
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    # Windows consoles and pipes may not default to UTF-8; never crash on a printed character.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--webhook", default="http://localhost:5678/webhook/arcvault/intake")
    ap.add_argument("--provider")
    ap.add_argument("--model")
    args = ap.parse_args()

    cases = json.loads((ROOT / "eval" / "eval_set.json").read_text(encoding="utf-8"))["cases"]
    # The run_id tags this batch of records so it can be found in the sheet.
    run_id = "samples-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    for c in cases:
        payload = {"source": c["source"], "sender": c["sender"], "message": c["message"], "run_id": run_id}
        if args.provider:
            payload["provider"] = args.provider
        if args.model:
            payload["model"] = args.model
        req = urllib.request.Request(args.webhook, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            rec = json.loads(r.read())
        if "routing" not in rec:
            print(f"#{c['id']} FAILED: {rec}")
            continue
        cls = rec.get("classification") or {}
        rt = rec["routing"]
        dest = "Escalation" if rt["escalated"] else rt["queue"]
        reasons = ",".join(x["code"] for x in rt["escalation_reasons"]) or "-"
        print(f"#{c['id']} {cls.get('category')!s:18} {cls.get('priority')!s:6} conf={cls.get('confidence')} "
              f"queue={rt['queue']!s:11} -> {dest!s:11} reasons={reasons}")
    print("\nRows appended to the Records tab of the Google Sheet.")


if __name__ == "__main__":
    main()
