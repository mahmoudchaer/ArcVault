# ArcVault Triage: Architecture

The LLM classifies, extracts and summarizes. Code routes and escalates, so those rules are unit-tested and changed in config without touching the prompt.

## 1. System design

```mermaid
flowchart LR
    T[Gmail / web form / webhook] --> N[Normalize & dedupe]
    N -->|auto-reply headers| X[Noise, no LLM call]
    N --> L[Classify, extract, summarize<br/>1 LLM call, strict JSON schema]
    L --> V[Validate<br/>retry once]
    V --> R[Route & escalate<br/>code]
    R --> S[(Records log)]
    S --> Q[Queue tabs<br/>Engineering, Product, Billing,<br/>Support, Escalation, Noise]
```

- **Triggers:** a new email (a dedicated Gmail plus-address only), a web form submission or a webhook call starts one n8n run. Each becomes the same envelope: source, sender, time, text.
- **One LLM call per ticket** returns category, priority, confidence, flags, identifiers, disputed amount and the team summary, under a strict JSON schema. Separate calls would resend the same message.
- **Validation:** invalid output is retried once, then escalated as a processing error; no ticket is dropped. An identifier not found in the message (formatting ignored, e.g. `9,934` = `9934`) is kept but labelled `(unverified)`. Not escalated or retried: a retry repeats the value, and the owning team can check it.
- **State:** tickets are independent. The only stored state is the records (one row per ticket in a Google Sheet, with model, prompt version, cost and latency) and the channel message IDs of the last 7 days, used to skip a redelivered email. A customer sending the same text twice gets two tickets.
- **Code:** all non-LLM logic is one file, `n8n/triage_logic.js`, unit-tested and copied into the n8n Code nodes at build time, so what's tested is what runs.

## 2. Routing

| Category | Queue |
|---|---|
| Bug Report, Incident/Outage | Engineering |
| Feature Request | Product |
| Billing Issue | Billing |
| Technical Question | Support |
| Not a request (spam, empty) | Noise, only at confidence ≥ 0.85 |

- **Vague messages** go to Support, which asks the customer for details. **Several issues in one message:** routed by the most urgent and flagged for forwarding.
- **Queues are tabs.** Every ticket is appended to the `Records` log. Each queue tab shows its tickets, sorted by priority then age. Escalated tickets appear only in the Escalation tab.
- **Noise is kept,** so a real ticket marked as noise can be recovered. Automatic replies are caught from email headers before any LLM call.

## 3. Escalation

Escalated tickets go to **one shared Escalation queue** with one owner. The record keeps the owning team and the reason codes: low confidence or a processing error means decide the route; outage, security or billing means alert the team now.

| Trigger | Rule and why |
|---|---|
| Low confidence | < 0.70, the brief's threshold. Not applied to vague tickets, which already go to Support. |
| Outage | category = Incident/Outage: matches the meaning, not the word, so "down for everyone" is caught and "no outage, just a question" isn't. |
| Wide impact | a bug or outage the sender says affects several or all users. |
| Billing > $500 | the **amount in error**, not the invoice total. Customers state it in many forms (two amounts, a fee, a percentage, "charged twice"), so the model reads it out as one number; code converts it to USD and applies the threshold. Sample #3 ($1,240 billed vs $980 contract = $260) goes to Billing unescalated. |
| Security | possible unauthorised access or data exposure. |
| Processing error | output still invalid after the retry. |

**Known limits:**
- **Prompt injection:** customer text is fenced as data, but a fooled model can still mislabel that ticket, e.g. send it to Noise or miss an outage. The damage stays within that ticket: the model has no tools, and Noise rows are kept.

## 4. At production scale

- **Reliability:** a queue between intake and processing so a provider outage delays tickets instead of failing them; a dead-letter queue for repeated failures; write the record before downstream calls.
- **Cost:** cache the static system prompt; batch non-urgent channels.
- **Latency:** 2–4 s is fine for background triage; stream if live chat is added.
- **Storage and monitoring:** a database and the real ticketing system replace the sheet. `scripts/monitor.py` counts error, retry, invented-value and confidence rates; alert limits come from the first weeks of real traffic.
- **Privacy:** mask personal data before it reaches the LLM provider.

## 5. Phase 2 (one more week)

1. **Incident grouping:** several "dashboard down" tickets become one incident, which also verifies wide impact.
2. **Real destinations:** Jira or Zendesk tickets, Slack alerts for outages and security issues.
3. **Reviewer feedback loop:** corrections on reviewed tickets give a live misroute rate and can become eval cases.
4. **Development and test split:** the labelled set grows from reviewed tickets; prompts are tuned on a development set and checked once on a fresh held-out set before each release.
5. **Better confidence:** agreement across runs plus other signals, thresholds set on labelled data.
6. **Split multi-issue messages** into linked tickets, one per team.

**Beyond a week:**
- **FAQ and auto-answers:** cluster recurring Technical Questions into an FAQ that Support maintains; once an answer is approved, matching requests get it automatically, and the ticket stays open if the customer replies.
- **Customer context from the CRM:** plan, contract value and SLA feed into priority and a due time.
- **Customer acknowledgements,** and automatic requests for details on vague tickets.
