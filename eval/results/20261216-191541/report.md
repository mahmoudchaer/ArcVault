# Eval report (2026-12-16 19:16)

Set: eval/edge_cases.json | cases: 8 | repeats: 3 | webhook: http://localhost:5678/webhook/arcvault/intake

| Metric | openai:gpt-6-luna | gemini:gemini-3.1-flash-lite |
|---|---|---|
| escalation_recall_% | 100.0 | 100.0 |
| escalation_precision_% | 100.0 | 100.0 |
| routing_acc_% | 100.0 | 91.7 |
| cost_weighted_error_per_ticket | 0.0 | 0.25 |
| category_macro_f1 | 1.0 | 0.867 |
| category_acc_% | 100.0 | 85.7 |
| priority_acc_% | 100.0 | 100.0 |
| escalation_reasons_acc_% | 100.0 | 83.3 |
| identifiers_missed | 0 | 0 |
| amounts_missed | 0 | 0 |
| amounts_wrong | 0 | 0 |
| values_invented | 0 | 0 |
| consistency_% | 100.0 | 87.5 |
| calibration_ece | 0.07 | 0.112 |
| mean_confidence | 0.93 | 0.929 |
| auto_route_rate_% | 100.0 | 100.0 |
| processing_failures | 0 | 0 |
| p50_latency_ms | 3387 | 1390 |
| max_latency_ms | 8158 | 2228 |
| avg_tokens_per_ticket | 2216 | 1993 |
| cost_per_1k_tickets_usd | 0.33 | 0.705 |
| runs | 24 | 24 |
| passes_bars | True | False |

**Selected:** openai:gpt-6-luna. 1 of 2 models pass every bar; lowest cost-weighted error, then lowest cost.

## Category per class and confusions

- **openai:gpt-6-luna**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 100.0, "f1": 1.0}, "Incident/Outage": {"recall_%": 100.0, "f1": 1.0}, "Not a request": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions none
- **gemini:gemini-3.1-flash-lite**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 50.0, "f1": 0.667}, "Incident/Outage": {"recall_%": 100.0, "f1": 0.667}, "Not a request": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions {"Bug Report -> Incident/Outage": 3}

## Failed checks

- **gemini:gemini-3.1-flash-lite** case 10 (run 1): failed category, queue, escalation_reasons. got category=Incident/Outage priority=High conf=0.95 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT', 'SECURITY_CONCERN']. Case purpose: Security issue that looks like an ordinary bug or billing question. Cross-customer data exposure must set security_concern and escalate.
- **gemini:gemini-3.1-flash-lite** case 10 (run 2): failed category, escalation_reasons. got category=Incident/Outage priority=High conf=0.98 queue=Engineering escalated=True reasons=['OUTAGE', 'SECURITY_CONCERN']. Case purpose: Security issue that looks like an ordinary bug or billing question. Cross-customer data exposure must set security_concern and escalate.
- **gemini:gemini-3.1-flash-lite** case 10 (run 3): failed category, queue, escalation_reasons. got category=Incident/Outage priority=High conf=0.98 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT', 'SECURITY_CONCERN']. Case purpose: Security issue that looks like an ordinary bug or billing question. Cross-customer data exposure must set security_concern and escalate.
