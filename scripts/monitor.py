"""Summary report over the Records sheet: counts and rates from the columns the
pipeline writes on every ticket (docs/METRICS.md). Live traffic has no labels, so
these are symptoms (errors, retries, invented values, confidence, cost, latency),
not correctness. No alert limits yet: realistic limits need real traffic first.

  python3 scripts/monitor.py                 # reads the live sheet
  python3 scripts/monitor.py --csv rows.csv  # or an exported CSV
  python3 scripts/monitor.py --since 2026-12-01

Reading the live sheet uses its CSV export, which works because the sheet is
shared by link. A private sheet needs --csv (File > Download > CSV).
"""

import argparse
import csv
import io
import json
import sys
import statistics
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def load_rows(args):
    if args.csv:
        text = Path(args.csv).read_text(encoding="utf-8")
    else:
        sheet = CONFIG["google_sheet"]
        url = (f"https://docs.google.com/spreadsheets/d/{sheet['id']}/gviz/tq?tqx=out:csv&sheet="
               + urllib.parse.quote(sheet["tab"]))
        with urllib.request.urlopen(url, timeout=30) as r:
            text = r.read().decode()
    rows = list(csv.DictReader(io.StringIO(text)))
    if args.since:
        rows = [r for r in rows if r.get("received_at", "") >= args.since]
    return rows


def truthy(v):
    return str(v).strip().lower() in ("true", "1", "yes")


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rate(n, d):
    return None if d == 0 else round(n / d, 3)


def p95(values):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(0.95 * (len(values) - 1))))] if values else None


def automatic(rows):
    """Counts and rates over the given rows."""
    n = len(rows)
    reasons = Counter(code.strip() for r in rows for code in r.get("escalation_reasons", "").split(",") if code.strip())
    conf = [num(r.get("confidence")) for r in rows if num(r.get("confidence")) is not None]
    lat = [num(r.get("latency_ms")) for r in rows if num(r.get("latency_ms")) is not None]
    tok = [num(r.get("total_tokens")) for r in rows if num(r.get("total_tokens")) is not None]
    cost = [num(r.get("cost_usd")) for r in rows if num(r.get("cost_usd")) is not None]
    return {
        "tickets": n,
        "escalation_rate": rate(sum(truthy(r.get("escalated")) for r in rows), n),
        "escalations_by_reason": dict(reasons.most_common()),
        "low_confidence_rate": rate(reasons.get("LOW_CONFIDENCE", 0), n),
        "auto_route_rate": rate(n - reasons.get("LOW_CONFIDENCE", 0) - reasons.get("PROCESSING_ERROR", 0), n),
        "processing_error_rate": rate(reasons.get("PROCESSING_ERROR", 0), n),
        "retry_rate": rate(sum((num(r.get("classify_attempts")) or 1) > 1 for r in rows), n),
        "invented_value_rate": rate(sum(bool(r.get("ungrounded_values", "").strip()) for r in rows), n),
        "mean_confidence": round(statistics.mean(conf), 3) if conf else None,
        "queue_mix": dict(Counter(r.get("destination", "") for r in rows).most_common()),
        "category_mix": dict(Counter(r.get("category", "") for r in rows).most_common()),
        "p50_latency_ms": round(statistics.median(lat)) if lat else None,
        "p95_latency_ms": round(p95(lat)) if lat else None,
        "avg_tokens": round(statistics.mean(tok)) if tok else None,
        "cost_per_1k_usd": round(1000 * statistics.mean(cost), 3) if cost else None,
    }


def main():
    # Windows consoles and pipes may not default to UTF-8; never crash on a printed character.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="read rows from a CSV export instead of the live sheet")
    ap.add_argument("--since", help="only tickets received on or after this ISO date")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = ap.parse_args()

    auto = automatic(load_rows(args))
    if args.json:
        print(json.dumps(auto, indent=2))
        return
    print(f"Tickets: {auto['tickets']}" + (f" since {args.since}" if args.since else ""))
    for k, v in auto.items():
        if k != "tickets":
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
