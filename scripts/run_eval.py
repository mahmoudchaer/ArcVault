"""Run the eval set through the real n8n pipeline and score it, per model.

Every case is POSTed to the n8n webhook with eval=true (not written to the sheet,
no duplicate check) and a unique run_id (so each run gets its own record_id). The same workflow,
prompts and routing code that serve production traffic are what get scored.

Examples:
  python3 scripts/run_eval.py --models openai:gpt-6-luna,gemini:gemini-3.1-flash-lite --repeats 3
  python3 scripts/run_eval.py --models mock:mock-model --cases 1,5
  python3 scripts/run_eval.py --set eval/edge_cases.json --models openai:gpt-6-luna

Writes eval/results/<timestamp>/ with raw.jsonl, summary.json and report.md.
"""

import argparse
import json
import sys
import statistics
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL_FIELDS = ["category", "priority", "reported_scope", "needs_info", "security_concern", "multiple_issues"]


def post(url, payload, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.loads(r.read())
    return body, round((time.time() - t0) * 1000)


def actual_value(rec, field):
    if field in ("queue", "escalated"):
        return rec["routing"][field]
    if field == "escalation_reasons":
        return sorted(r["code"] for r in rec["routing"]["escalation_reasons"])
    return (rec.get("classification") or {}).get(field)


def matches(expected, actual):
    if isinstance(expected, list):  # several acceptable values
        return actual in expected
    return expected == actual


def norm(s):
    return str(s).lower().strip().lstrip("#")


def score_case(case, rec):
    """Returns {check_name: bool}. Only fields present in expected are scored."""
    exp = case["expected"]
    checks = {}
    if "PROCESSING_ERROR" in [r["code"] for r in rec["routing"]["escalation_reasons"]]:
        checks["processed"] = False
        return checks
    for field in LABEL_FIELDS + ["queue", "escalated"]:
        if field in exp:
            checks[field] = matches(exp[field], actual_value(rec, field))
    if "escalation_reasons" in exp:
        checks["escalation_reasons"] = sorted(exp["escalation_reasons"]) == actual_value(rec, "escalation_reasons")
    ids = (rec.get("extraction") or {}).get("identifiers") or {}
    for key, values in exp.get("identifiers", {}).items():
        found = [norm(v) for v in ids.get(key, [])]
        for v in values:
            checks[f"id:{key}:{v}"] = any(norm(v) in f for f in found)
    x = rec.get("extraction") or {}
    for key in ("disputed_amount", "currency"):
        if key in exp:
            checks[f"amount:{key}"] = x.get(key) == exp[key]
    return checks


def run_one(webhook, provider, model, case, repeat, stamp):
    payload = {
        "source": case["source"], "sender": case.get("sender"), "message": case["message"],
        "headers": case.get("headers"),
        "provider": provider, "model": model, "eval": True,
        "run_id": f"eval-{stamp}-{provider}-{model}-{case['id']}-{repeat}",
    }
    try:
        rec, wall_ms = post(webhook, payload)
        if "routing" not in rec:
            raise RuntimeError(f"unexpected response: {str(rec)[:200]}")
        return {"provider": provider, "model": model, "case": case["id"], "repeat": repeat, "record": rec,
                "wall_ms": wall_ms, "checks": score_case(case, rec)}
    except Exception as e:  # keep going; a failed call is scored as a failure
        return {"provider": provider, "model": model, "case": case["id"], "repeat": repeat, "error": str(e),
                "checks": {"processed": False}}


def pct(num, den):
    return None if den == 0 else round(100 * num / den, 1)


# Error costs for the cost-weighted error (see docs/METRICS.md): a missed
# escalation is the most expensive mistake, an unneeded one the cheapest.
ERROR_COST = {"missed_escalation": 10, "wrong_queue": 3, "extra_escalation": 1}

# Selection bars, fixed before running (docs/METRICS.md).
BARS = {"escalation_recall_%": 100, "routing_acc_%": 90, "consistency_%": 95}


def expected_label(exp, actual):
    """A list in expected means several answers are acceptable: count a match as that answer."""
    if isinstance(exp, list):
        return actual if actual in exp else exp[0]
    return exp


def macro_f1(pairs):
    """pairs: [(expected, predicted)]. Macro-F1 over every label that occurs on either side."""
    labels = sorted({str(e) for e, _ in pairs} | {str(p) for _, p in pairs})
    f1s, per = [], {}
    for lab in labels:
        tp = sum(1 for e, p in pairs if str(e) == lab and str(p) == lab)
        fp = sum(1 for e, p in pairs if str(e) != lab and str(p) == lab)
        fn = sum(1 for e, p in pairs if str(e) == lab and str(p) != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[lab] = {"recall_%": pct(tp, tp + fn), "f1": round(f1, 3)}
        f1s.append(f1)
    return (round(statistics.mean(f1s), 3) if f1s else None), per


def ece(points, bins=5):
    """Expected calibration error: |confidence - accuracy| averaged over confidence bins, weighted by size."""
    if not points:
        return None
    total, n = 0.0, len(points)
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        inside = [(c, ok) for c, ok in points if (lo <= c < hi) or (b == bins - 1 and c == 1.0)]
        if inside:
            total += len(inside) / n * abs(statistics.mean(c for c, _ in inside) - statistics.mean(ok for _, ok in inside))
    return round(total, 3)


def summarize(results, cases):
    by_case = {c["id"]: c for c in cases}
    s = {}
    ok = [r for r in results if "record" in r and r["checks"].get("processed", True)]
    checks = [r["checks"] for r in results]

    def acc(field):
        vals = [c[field] for c in checks if field in c]
        return pct(sum(vals), len(vals))

    # --- decision quality ---
    tp = fp = fn = 0
    routing_ok, cost = [], 0
    for r in results:
        exp = by_case[r["case"]]["expected"]
        if "record" not in r:
            continue
        got_esc = r["record"]["routing"]["escalated"]
        if "escalated" in exp:
            tp += exp["escalated"] and got_esc
            fp += (not exp["escalated"]) and got_esc
            fn += exp["escalated"] and not got_esc
            cost += ERROR_COST["missed_escalation"] * (exp["escalated"] and not got_esc)
            cost += ERROR_COST["extra_escalation"] * ((not exp["escalated"]) and got_esc)
        if "queue" in exp:
            q_ok = matches(exp["queue"], r["record"]["routing"]["queue"])
            cost += ERROR_COST["wrong_queue"] * (not q_ok)
            routing_ok.append(q_ok and r["checks"].get("escalated", True))
    s["escalation_recall_%"] = pct(tp, tp + fn)
    s["escalation_precision_%"] = pct(tp, tp + fp)
    s["routing_acc_%"] = pct(sum(routing_ok), len(routing_ok))
    s["cost_weighted_error_per_ticket"] = round(cost / len(results), 2) if results else None

    # --- classification quality ---
    pairs = []
    for r in ok:
        exp = by_case[r["case"]]["expected"].get("category")
        if exp is not None:
            got = (r["record"].get("classification") or {}).get("category")
            pairs.append((expected_label(exp, got), got))
    s["category_macro_f1"], s["_category_per_class"] = macro_f1(pairs)
    s["_confusion"] = {f"{e} -> {g}": n for (e, g), n in sorted(Counter(pairs).items()) if e != g}
    s["category_acc_%"] = acc("category")
    s["priority_acc_%"] = acc("priority")
    s["escalation_reasons_acc_%"] = acc("escalation_reasons")

    # --- extraction quality: missed, wrong, invented ---
    id_checks = [v for c in checks for k, v in c.items() if k.startswith("id:")]
    s["identifiers_missed"] = sum(1 for v in id_checks if not v)
    amt_wrong = amt_missed = 0
    for r in ok:
        exp = by_case[r["case"]]["expected"]
        got = r["record"].get("extraction") or {}
        for k in ("disputed_amount", "currency"):
            if k not in exp:
                continue
            v = exp[k]
            if got.get(k) is None:
                amt_missed += 1
            elif got.get(k) != v:
                amt_wrong += 1
    s["amounts_missed"] = amt_missed
    s["amounts_wrong"] = amt_wrong
    s["values_invented"] = sum(len(r["record"]["meta"].get("ungrounded_values") or []) for r in ok)

    # --- consistency ---
    groups = defaultdict(list)
    for r in ok:
        c = r["record"].get("classification") or {}
        groups[r["case"]].append((c.get("category"), c.get("priority"), r["record"]["routing"]["queue"],
                                  r["record"]["routing"]["escalated"]))
    multi = [g for g in groups.values() if len(g) > 1]
    s["consistency_%"] = pct(sum(len(set(g)) == 1 for g in multi), len(multi)) if multi else None

    # --- calibration: does stated confidence match how often routing is right? ---
    points = []
    for r in ok:
        conf = (r["record"].get("classification") or {}).get("confidence")
        exp = by_case[r["case"]]["expected"]
        if conf is not None and "queue" in exp:
            right = matches(exp["queue"], r["record"]["routing"]["queue"]) and r["checks"].get("escalated", True)
            points.append((conf, 1.0 if right else 0.0))
    s["calibration_ece"] = ece(points)
    s["mean_confidence"] = round(statistics.mean(c for c, _ in points), 3) if points else None
    s["auto_route_rate_%"] = pct(sum(1 for r in ok if not any(x["code"] == "LOW_CONFIDENCE"
                                   for x in r["record"]["routing"]["escalation_reasons"])), len(ok))

    # --- reliability and cost ---
    recs = [r["record"] for r in ok]
    s["processing_failures"] = sum(1 for r in results if not r["checks"].get("processed", True))
    s["p50_latency_ms"] = round(statistics.median(r["meta"]["latency_ms"] for r in recs)) if recs else None
    s["max_latency_ms"] = max(r["meta"]["latency_ms"] for r in recs) if recs else None
    s["avg_tokens_per_ticket"] = round(statistics.mean(r["meta"]["total_tokens"] for r in recs)) if recs else None
    costs = [r["meta"].get("cost_usd") for r in recs if r["meta"].get("cost_usd") is not None]
    s["cost_per_1k_tickets_usd"] = round(1000 * statistics.mean(costs), 3) if costs else None
    s["runs"] = len(results)

    s["passes_bars"] = (s["processing_failures"] == 0 and s["values_invented"] == 0
                        and all(s.get(k) is not None and s[k] >= v for k, v in BARS.items()))
    return s


def pick_model(summaries):
    """Selection rule from docs/METRICS.md: pass every bar, then lowest cost-weighted error, then cheapest."""
    if any(s["consistency_%"] is None for s in summaries.values()):
        return None, "Not applied: consistency needs --repeats 2 or more."
    passing = [m for m, s in summaries.items() if s["passes_bars"]]
    if not passing:
        return None, "No model passes every bar."
    best = min(passing, key=lambda m: (summaries[m]["cost_weighted_error_per_ticket"],
                                       summaries[m]["cost_per_1k_tickets_usd"] or 1e9))
    return best, f"{len(passing)} of {len(summaries)} models pass every bar; lowest cost-weighted error, then lowest cost."


def report_md(summaries, results, cases, args):
    lines = [f"# Eval report ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"Set: {args.set} | cases: {len(cases)} | repeats: {args.repeats} | webhook: {args.webhook}", ""]
    models = list(summaries)
    metrics = [k for k in next(iter(summaries.values())) if not k.startswith("_")]
    lines.append("| Metric | " + " | ".join(models) + " |")
    lines.append("|---|" + "---|" * len(models))
    for m in metrics:
        lines.append(f"| {m} | " + " | ".join(str(summaries[k][m]) for k in models) + " |")
    best, why = pick_model(summaries)
    lines += ["", f"**Selected:** {best or 'none'}. {why}", "", "## Category per class and confusions", ""]
    for k in models:
        lines.append(f"- **{k}**: per class {json.dumps(summaries[k]['_category_per_class'])}; "
                     f"confusions {json.dumps(summaries[k]['_confusion']) if summaries[k]['_confusion'] else 'none'}")
    lines += ["", "## Failed checks", ""]
    by_case = {c["id"]: c for c in cases}
    any_fail = False
    for r in sorted(results, key=lambda r: (r["provider"], r["model"], r["case"], r["repeat"])):
        failed = [k for k, v in r["checks"].items() if not v]
        invented = (r.get("record", {}).get("meta") or {}).get("ungrounded_values") or []
        if not failed and not invented:
            continue
        any_fail = True
        detail = r.get("error", "")
        if "record" in r:
            rec = r["record"]
            c = rec.get("classification") or {}
            detail = (f"got category={c.get('category')} priority={c.get('priority')} conf={c.get('confidence')} "
                      f"queue={rec['routing']['queue']} escalated={rec['routing']['escalated']} "
                      f"reasons={[x['code'] for x in rec['routing']['escalation_reasons']]}"
                      + (f" invented={invented}" if invented else ""))
        lines.append(f"- **{r['provider']}:{r['model']}** case {r['case']} (run {r['repeat']}): "
                     f"failed {', '.join(failed) or 'none'}. {detail}. Case purpose: {by_case[r['case']]['reason']}")
    if not any_fail:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main():
    # Windows consoles and pipes may not default to UTF-8; never crash on a printed character.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True, help="comma list of provider:model, e.g. openai:gpt-6-luna,gemini:gemini-3.1-flash-lite")
    ap.add_argument("--repeats", type=int, default=1, help="runs per case; >1 measures consistency")
    ap.add_argument("--set", default="eval/eval_set.json", help="case file (default: the 5 given samples)")
    ap.add_argument("--cases", default="", help="comma list of case ids (default: all)")
    ap.add_argument("--webhook", default="http://localhost:5678/webhook/arcvault/intake")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    eval_set = json.loads((ROOT / args.set).read_text(encoding="utf-8"))
    cases = eval_set["cases"]
    if args.cases:
        wanted = {int(x) for x in args.cases.split(",")}
        cases = [c for c in cases if c["id"] in wanted]
    models = [m.split(":", 1) for m in args.models.split(",")]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    jobs = [(p, m, c, rep) for p, m in models for c in cases for rep in range(1, args.repeats + 1)]
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        results = list(ex.map(lambda j: run_one(args.webhook, *j, stamp), jobs))

    summaries = {}
    for p, m in models:
        summaries[f"{p}:{m}"] = summarize([r for r in results if r["provider"] == p and r["model"] == m], cases)

    out = ROOT / "eval" / "results" / stamp
    out.mkdir(parents=True, exist_ok=True)
    with (out / "raw.jsonl").open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    (out / "summary.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    report = report_md(summaries, results, cases, args)
    (out / "report.md").write_text(report, encoding="utf-8")
    print(report)
    print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
