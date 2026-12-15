# ArcVault Triage

An n8n pipeline that reads customer messages from email, a web form or a support portal, classifies and summarizes each one with an LLM, routes it to the right team queue, and flags urgent or uncertain tickets for human review. Every ticket becomes one row in a Google Sheet.

## Quick start

Requires Docker, Node 22+ and Python 3.10+.

```bash
cp .env.example .env              # add OPENAI_API_KEY and GEMINI_API_KEY
docker compose up -d
node n8n/deploy.mjs --fresh       # builds and deploys the workflow to n8n
# select the Google Sheets credential in the editor first (docs/SETUP.md)
python3 scripts/run_samples.py    # sends the 5 sample messages
```

The n8n editor is at http://localhost:5678. The Google Sheet output needs a one-time credential: see [docs/SETUP.md](docs/SETUP.md), which also covers Gmail, the web form and Windows.

## Usage

Send a message to the webhook:

```bash
curl -X POST http://localhost:5678/webhook/arcvault/intake -H "Content-Type: application/json" \
  -d '{"source":"email","sender":"me@example.com","message":"Our dashboard is down for all users."}'
```

The response is the full ticket record: category, priority, confidence, extracted fields, queue, escalation and summary.

Compare models on the labelled cases:

```bash
python3 scripts/run_eval.py --models openai:gpt-6-luna,gemini:gemini-3.1-flash-lite --repeats 3
```

## Tests

```bash
node --test tests/*.test.mjs
```

## Project layout

| Path | Contents |
|---|---|
| `prompts/` | The classification prompt and its JSON schema |
| `n8n/` | Routing and escalation logic, the workflow builder, and the generated workflow |
| `config.json` | All settings except API keys: queues, thresholds, models, Sheet ID |
| `eval/` | Labelled cases for evaluation |
| `scripts/` | Run the samples, evaluate models, monitor the Sheet |
| `tests/` | Unit tests and a mock LLM |
| `docs/` | Architecture, prompts, metrics and setup |

## Documentation

- [Architecture](docs/ARCHITECTURE.md): design, routing, escalation, scale and Phase 2 ([PDF](docs/ARCHITECTURE.pdf))
- [Prompts](docs/PROMPTS.md): the prompt and why it's written that way
- [Metrics](docs/METRICS.md): evaluation, model selection and monitoring
- [Setup](docs/SETUP.md): channels, the Google Sheet, Windows
