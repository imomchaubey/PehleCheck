# PehleCheck

Paste a Hinglish investment pitch and get a risk card: what was found, or not found, on the
RBI Alert List and the SEBI Investment Adviser and Research Analyst lists, with each list's date,
a link to the official source, and next steps. Rules decide the risk level. It never confirms
that anyone is who they say they are.

## Setup

Needs [uv](https://docs.astral.sh/uv/). Python 3.12 is fetched by uv.

```sh
uv sync
uv run python -m app.ingest all        # downloads the three lists, about 3 minutes
uv run uvicorn app.main:app            # http://127.0.0.1:8000
```

Run the ingest again to refresh. A source that fails keeps its previous copy.

Optional Gemini explanation: copy `.env.example` to `.env`, set `GEMINI_API_KEY`, and serve with
`uv run --env-file .env uvicorn app.main:app`. Without a key the card uses a template.

API: `POST /check` with `{"text": "..."}`; `GET /health`.

## Tests

```sh
uv run pytest
uv run python -m evals.run_eval        # 40 synthetic messages, fails on any false reassurance
```

## Docker

The image ships no list data. Mount a volume at `/data` and ingest into it.

```sh
docker build -t pehlecheck .
docker run --rm -v pehlecheck-data:/data pehlecheck python -m app.ingest all
docker run -p 8000:8000 -v pehlecheck-data:/data pehlecheck
```

Pass `-e GEMINI_API_KEY` to the last command to switch the explanation on.

## MCP

Tools: `verify_entity`, `check_claims`, `list_freshness`. Ingest first, then add to your client:

```json
{
  "mcpServers": {
    "pehlecheck": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/PehleCheck", "python", "-m", "app.mcp_server"]
    }
  }
}
```

## Limits

- The MVP covers three lists. Stock brokers (INZ numbers) are not checked.
- A firm that uses a phone, website or UPI ID missing from SEBI's record is flagged, even if the
  contact is its own. SEBI's lists hold no websites or UPI IDs; the website is taken from the
  firm's e-mail domain.
- Only Indian 10-digit phone numbers are compared. An e-mail address or Telegram or Instagram
  handle that is not on a named firm's record is a caution, not impersonation.
- Names are matched by spelling. A heavily misspelt name, or a one-word adviser name with no
  mention of SEBI, registration, advice or research, is not matched. A one-word or everyday-word
  adviser name never gives more than a caution on its own.
- Links to regulators and large platforms (SEBI, SmartODR, WhatsApp, YouTube, LinkedIn and so on)
  are not compared.
- Claim rules are keyword patterns in Hinglish, English and some Hindi.
- Phone numbers, e-mails and UPI IDs are masked before the Gemini call. Names in a pitch are not.
  Google uses free-tier prompts to improve its products.
- Only a SHA-256 hash of each checked message is stored.
