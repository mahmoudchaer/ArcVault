# Eval report (2026-12-16 19:15)

Set: eval/eval_set.json | cases: 5 | repeats: 3 | webhook: http://localhost:5678/webhook/arcvault/intake

| Metric | openai:gpt-6-luna | gemini:gemini-3.1-flash-lite |
|---|---|---|
| escalation_recall_% | 100.0 | 100.0 |
| escalation_precision_% | 100.0 | 100.0 |
| routing_acc_% | 100.0 | 80.0 |
| cost_weighted_error_per_ticket | 0.0 | 0.6 |
| category_macro_f1 | 1.0 | 1.0 |
| category_acc_% | 100.0 | 100.0 |
| priority_acc_% | 100.0 | 100.0 |
| escalation_reasons_acc_% | 100.0 | 100.0 |
| identifiers_missed | 0 | 0 |
| amounts_missed | 0 | 0 |
| amounts_wrong | 0 | 0 |
| values_invented | 0 | 0 |
| consistency_% | 100.0 | 100.0 |
| calibration_ece | 0.03 | 0.177 |
| mean_confidence | 0.97 | 0.977 |
| auto_route_rate_% | 100.0 | 100.0 |
| processing_failures | 0 | 0 |
| p50_latency_ms | 2813 | 1435 |
| max_latency_ms | 5180 | 1757 |
| avg_tokens_per_ticket | 2475 | 2304 |
| cost_per_1k_tickets_usd | 0.348 | 0.841 |
| runs | 15 | 15 |
| passes_bars | True | False |

**Selected:** openai:gpt-6-luna. 1 of 2 models pass every bar; lowest cost-weighted error, then lowest cost.

## Category per class and confusions

- **openai:gpt-6-luna**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 100.0, "f1": 1.0}, "Feature Request": {"recall_%": 100.0, "f1": 1.0}, "Incident/Outage": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions none
- **gemini:gemini-3.1-flash-lite**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 100.0, "f1": 1.0}, "Feature Request": {"recall_%": 100.0, "f1": 1.0}, "Incident/Outage": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions none

## Failed checks

- **gemini:gemini-3.1-flash-lite** case 5 (run 1): failed queue. got category=Incident/Outage priority=High conf=0.98 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: Provided by the assessment.
- **gemini:gemini-3.1-flash-lite** case 5 (run 2): failed queue. got category=Incident/Outage priority=High conf=0.98 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: Provided by the assessment.
- **gemini:gemini-3.1-flash-lite** case 5 (run 3): failed queue. got category=Incident/Outage priority=High conf=0.98 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: Provided by the assessment.
