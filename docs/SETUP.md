# Setup details

The README covers the quick start. This page has the one-time setup for the channels and the output sheet, plus Windows commands.

## Windows

Use these in PowerShell in place of the README's commands:

```powershell
Copy-Item .env.example .env     # then put your API keys in .env
node --test tests/*.test.mjs
docker compose up -d
node n8n/deploy.mjs --fresh     # first time only; afterwards: node n8n/deploy.mjs
```

Use `python` wherever the README says `python3`: on Windows, `python3` is often a Microsoft Store stub.

Sending one message by hand:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:5678/webhook/arcvault/intake -ContentType 'application/json' `
  -Body '{"source":"email","sender":"me@example.com","message":"Our dashboard is down for all users."}'
```

## Intake channels

- **Webhook / support portal:** `POST http://localhost:5678/webhook/arcvault/intake` with `{"source": "...", "sender": "...", "message": "..."}`. A caller that retries can add a `delivery_id`; a repeat with the same id is skipped. Without one, every call is a new ticket.
- **Web form:** http://localhost:5678/form/a7c1e7a2-0000-4000-8000-000000000002
- **Gmail:** set `gmail.intake_address` in `config.json` to a plus-address of your inbox (e.g. `yourname+arcvault@gmail.com`) and send support mail there. The trigger reads only unread mail sent to that address; with the field empty, deploy keeps it disabled. In the editor, add a Gmail OAuth2 credential to it, enable it and publish; `deploy.mjs` keeps the credential and on/off state, and takes the filter from config.

## Google Sheet (the output)

1. In the same Google Cloud project as Gmail, enable the **Google Sheets API** and **Google Drive API**.
2. Create a spreadsheet with one tab named `Records`. Put its ID (the part of the URL between `/d/` and `/edit`) in `config.json` under `google_sheet.id`.
3. In the editor, open the **Append to Records Sheet** node, create a *Google Sheets OAuth2 API* credential with the same Client ID and Secret, and select it.
4. Run `node n8n/deploy.mjs`. The first publish fails until this credential is set.

Cells are written as RAW, so a customer message starting with `=` is stored as text and never evaluated as a formula.

### Queue tabs

`Records` is the full log: the workflow appends every ticket there. Each queue is a tab that shows only its tickets, High priority first, then oldest first, and updates as rows arrive (like a saved view in a helpdesk). Escalated tickets have `destination = Escalation`, so they appear only in the Escalation tab, never in their team's tab; the owning team stays in the `queue` column.

Create six tabs: `Engineering`, `Product`, `Billing`, `Support`, `Escalation`, `Noise`. In each one:
- cell **A1**: `=ARRAYFORMULA(Records!A1:AH1)` (the header row; without ARRAYFORMULA only the first title shows)
- cell **A2**: the formula below, with `Engineering` replaced by the tab's name:

```
=IFERROR(SORT(FILTER(Records!A2:AH, Records!H2:H="Engineering"),
  FILTER(ARRAYFORMULA(IFERROR(MATCH(Records!F2:F, {"High";"Medium";"Low"}, 0), 4)*100000+ROW(Records!F2:F)),
         Records!H2:H="Engineering"), TRUE), "")
```

Column H is `destination` and column F is `priority`. The sort key is the priority rank (High = 1) times 100,000 plus the row number: rows are appended in arrival order, so tickets of the same priority stay oldest first. One numeric key is needed because SORT rejects the text timestamps as a second sort column. An empty queue shows only its header.

## Testing without an API key

`python3 tests/mock_llm.py` starts a fake OpenAI-compatible endpoint on :8787; pass `--provider mock` to `run_samples.py` or `--models mock:mock-model` to `run_eval.py`, or set `llm.default_provider` to `mock` in the config. It exercises every branch (routing, escalation, noise, retry, failure), but its labels are keyword rules, not a model, so its accuracy numbers mean nothing.

## After changing the prompt, config or logic

Run the tests, then `node n8n/deploy.mjs`, then re-run the eval. The deploy keeps the Gmail and Sheets credentials you selected in the editor. Bump `prompt_version` in `config.json` whenever you change the prompt or the schema; every record carries it, so results always say which version produced them. The architecture PDF is regenerated with `python3 scripts/docs_to_pdf.py`.
