# Metrics (appendix)

The split follows one question: **do we know the right answer?** If yes (labeled eval set), measure correctness offline to choose a model and approve changes. If no (live traffic), watch signals the pipeline writes on every ticket.

## 1. Offline evaluation: `scripts/run_eval.py`

Every case runs through the live n8n workflow (same prompt, same routing code), 3 times per model, without writing to the sheet. Results go to `eval/results/<timestamp>/report.md`.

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

**Sets:**
- the brief's 5 samples (`eval_set.json`);
- 8 edge cases, each with its reason (`edge_cases.json`);
- 12 test cases written after the prompt was frozen (`test_set.json`).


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
