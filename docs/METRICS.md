# Metrics (appendix)

The split follows one question: **do we know the right answer?** If yes (labeled eval set), measure correctness offline to choose a model and approve changes. If no (live traffic), watch signals the pipeline writes on every ticket.

## 1. Offline evaluation: `scripts/run_eval.py`

Every case runs through the live n8n workflow (same prompt, same routing code), without writing to the sheet; the final runs used `--repeats 3`. Results go to `eval/results/<timestamp>/report.md`; the three final v3 runs are committed (`20261216-191516`, `-191541`, `-191621`).

| Metric | Why | Bar |
|---|---|---|
| **Escalation recall** | A missed outage, security issue or large billing error is the most expensive mistake | **100%** |
| **Routing accuracy** (queue and escalation both right) | The decision the business actually experiences | **≥ 90%** |
| **Consistency** (same category, priority, queue and escalation on all repeats) | Same ticket, same answer | **≥ 95%** |
| **Invented values** (identifier not in the message) | Teams act on invoice numbers directly, so an invented one is worse than a missing one | **0** |
| **Failures** | A cheap model that fails isn't cheap | **0** |
| Cost-weighted error (missed escalation 10, wrong queue 3, extra escalation 1) | Plain accuracy treats a missed outage like a Feature/Bug mix-up | Tie-break |
| Escalation precision, category macro-F1 and confusions, priority accuracy, calibration (ECE), cost and latency | Context; most carry little weight on 5–12 cases | Reported |

**Selection rule (fixed before running):** pass every bar, then the lowest cost-weighted error, then the lowest cost.

**Results (final prompt v3, 3 runs per case, both models at their provider's default temperature):**

| | gpt-6-luna | gemini-3.1-flash-lite |
|---|---|---|
| Brief's 5 samples: routing / escalation recall / consistency | 100% / 100% / 100% | **80%** / 100% / 100% |
| 8 edge cases: routing / consistency | 100% / 100% | **92%** / **88%** |
| 12 test cases: routing / consistency | 100% / **83%** | **75%** / **83%** |
| Cost per 1,000 tickets, median latency | $0.33–0.37, 2.8–3.4 s | $0.71–0.84, 1.4 s |

**gpt-6-luna passes every bar on the brief's samples and the edge cases and routes every case correctly on all three sets.** Its one miss is consistency on the test set (83% against a 95% bar), and I accepted it as a judgement call:
- Luna's two unstable cases changed a label, never the decision: Medium vs High on a billing ticket escalated every time, and Bug vs Technical Question on a vague message sent to Support every time.
- Gemini's misses changed what happened to the ticket: the outage sample and a clear bug sent to Support as "needs info", and a data-exposure report labelled an outage.
- Luna is also less than half the price.

**Temperature:** Google recommends leaving Gemini 3 at its default temperature, so the final runs do. In earlier runs at temperature 0 Gemini did better (100% on the samples, 92% on the test set), so for this task its default hurt it. Luna doesn't accept a custom temperature.

**Only two models were compared,** and neither model's thinking level was tuned. A wider comparison, ranked by price per quality with error costs agreed with the business, is Phase 2 (ARCHITECTURE.md §5). Latency is not a deciding factor: one call per ticket, a couple of seconds apart.

**Lesson:** consistency should have measured the decision (queue and escalation), with label consistency reported separately. Changing the bar after seeing the results would fit the rule to the answer, so it's stated here as a known deviation.

**Confidence:** across all final eval runs (both models), stated confidence went below 0.70 only on vague tickets, which the rule exempts. On clear tickets it never fell below 0.85, and Gemini's 14 wrong routes were all at 0.85 or higher.

**Sets:**
- the brief's 5 samples (`eval_set.json`);
- 8 edge cases, each with its reason (`edge_cases.json`);
- 12 test cases written after the prompt was frozen (`test_set.json`).

The test set was written after the prompt was frozen at v2 and run once (luna 94%, Gemini 83%). It found two rule flaws that were then fixed in v3, so it is now development data. 25 hand-written cases show the method works, not a precise accuracy figure. A fresh held-out set from reviewed production tickets is Phase 2.

## 2. Live traffic: `scripts/monitor.py`

A small report over the Records sheet. It counts what the pipeline already writes on every ticket, so it needs no labels:
- processing-error and retry rates (a provider or prompt problem);
- invented-value rate, the one correctness check that needs no label;
- low-confidence rate and mean confidence;
- escalation rate by reason, queue and category mix;
- p50/p95 latency, tokens and cost per 1,000 tickets.

There are no alert limits yet. Realistic limits come from watching real traffic first, not from guesses. To look at one model or prompt version, filter the sheet on its `model` / `prompt_version` columns, or use `--since`.

These counts can't tell whether a route was *correct*. Measuring that on live traffic needs reviewer corrections (misroute rate, missed escalations), which is Phase 2 (ARCHITECTURE.md §5).

**Sources:**
- escalation recall before precision: [Fini](https://www.usefini.com/guides/ai-email-triage-systems-escalation-automation-balance);
- macro-F1 for uneven ticket categories: [arXiv 2605.15680](https://arxiv.org/pdf/2605.15680), [arXiv 2610.31657](https://arxiv.org/pdf/2610.31657);
- cost-weighted errors: [Digital Applied](https://www.digitalapplied.com/blog/ai-triage-human-review-cost);
- held-out sets for prompt tuning: [OPRO](https://arxiv.org/pdf/2309.03409).

The 90% and 95% bars and the 10/3/1 weights are my own judgement.
