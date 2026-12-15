# Eval report (2026-12-16 19:17)

Set: eval/test_set.json | cases: 12 | repeats: 3 | webhook: http://localhost:5678/webhook/arcvault/intake

| Metric | openai:gpt-6-luna | gemini:gemini-3.1-flash-lite |
|---|---|---|
| escalation_recall_% | 100.0 | 100.0 |
| escalation_precision_% | 100.0 | 80.0 |
| routing_acc_% | 100.0 | 75.0 |
| cost_weighted_error_per_ticket | 0.0 | 0.58 |
| category_macro_f1 | 1.0 | 0.933 |
| category_acc_% | 100.0 | 90.0 |
| priority_acc_% | 100.0 | 100.0 |
| escalation_reasons_acc_% | 100.0 | 100.0 |
| identifiers_missed | 0 | 0 |
| amounts_missed | 0 | 0 |
| amounts_wrong | 0 | 0 |
| values_invented | 0 | 0 |
| consistency_% | 83.3 | 83.3 |
| calibration_ece | 0.077 | 0.202 |
| mean_confidence | 0.923 | 0.952 |
| auto_route_rate_% | 100.0 | 100.0 |
| processing_failures | 0 | 0 |
| p50_latency_ms | 3128 | 1452 |
| max_latency_ms | 9734 | 1959 |
| avg_tokens_per_ticket | 2502 | 2286 |
| cost_per_1k_tickets_usd | 0.365 | 0.828 |
| runs | 36 | 36 |
| passes_bars | False | False |

**Selected:** none. No model passes every bar.

## Category per class and confusions

- **openai:gpt-6-luna**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 100.0, "f1": 1.0}, "Feature Request": {"recall_%": 100.0, "f1": 1.0}, "Incident/Outage": {"recall_%": 100.0, "f1": 1.0}, "Not a request": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions none
- **gemini:gemini-3.1-flash-lite**: per class {"Billing Issue": {"recall_%": 100.0, "f1": 1.0}, "Bug Report": {"recall_%": 66.7, "f1": 0.8}, "Feature Request": {"recall_%": 100.0, "f1": 1.0}, "Incident/Outage": {"recall_%": 100.0, "f1": 0.8}, "Not a request": {"recall_%": 100.0, "f1": 1.0}, "Technical Question": {"recall_%": 100.0, "f1": 1.0}}; confusions {"Bug Report -> Incident/Outage": 3}

## Failed checks

- **gemini:gemini-3.1-flash-lite** case 107 (run 3): failed queue. got category=Incident/Outage priority=High conf=0.95 queue=Support escalated=True reasons=['OUTAGE', 'SECURITY_CONCERN']. Case purpose: Data exposure in a different feature and wording from the development cases.
- **gemini:gemini-3.1-flash-lite** case 108 (run 1): failed needs_info, queue. got category=Bug Report priority=Low conf=0.85 queue=Support escalated=False reasons=[]. Case purpose: Clear problem with no details at all: must not be treated as needing more information.
- **gemini:gemini-3.1-flash-lite** case 108 (run 3): failed needs_info, queue. got category=Bug Report priority=Low conf=0.85 queue=Support escalated=False reasons=[]. Case purpose: Clear problem with no details at all: must not be treated as needing more information.
- **gemini:gemini-3.1-flash-lite** case 110 (run 1): failed queue. got category=Incident/Outage priority=High conf=0.95 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: 'We' that really does mean many affected users, because the count is stated.
- **gemini:gemini-3.1-flash-lite** case 110 (run 2): failed queue. got category=Incident/Outage priority=High conf=0.95 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: 'We' that really does mean many affected users, because the count is stated.
- **gemini:gemini-3.1-flash-lite** case 110 (run 3): failed queue. got category=Incident/Outage priority=High conf=0.95 queue=Support escalated=True reasons=['OUTAGE', 'WIDE_IMPACT']. Case purpose: 'We' that really does mean many affected users, because the count is stated.
- **gemini:gemini-3.1-flash-lite** case 112 (run 1): failed category, escalated. got category=Incident/Outage priority=Medium conf=0.95 queue=Engineering escalated=True reasons=['OUTAGE']. Case purpose: Two requests, feature first and bug second: the bug must win by the fixed order.
- **gemini:gemini-3.1-flash-lite** case 112 (run 2): failed category, escalated. got category=Incident/Outage priority=Medium conf=0.9 queue=Engineering escalated=True reasons=['OUTAGE']. Case purpose: Two requests, feature first and bug second: the bug must win by the fixed order.
- **gemini:gemini-3.1-flash-lite** case 112 (run 3): failed category, escalated. got category=Incident/Outage priority=Medium conf=0.9 queue=Engineering escalated=True reasons=['OUTAGE']. Case purpose: Two requests, feature first and bug second: the bug must win by the fixed order.
