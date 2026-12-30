# PehleCheck

**Check an investment pitch before you pay.** Paste a Hinglish, English or Hindi message and get a
risk card: what was found, or not found, on the RBI Alert List and the SEBI Investment Adviser and
Research Analyst lists, with each list's date, a link to the official source, and next steps.

Built with FastAPI, SQLite, rule-based matching, an optional Gemini explanation and an MCP server.

## Screenshots

_Coming soon._

<!-- Add images under docs/screenshots/ and link them here:
![Risk card](docs/screenshots/risk-card.png)
-->

## Safety guarantees

- **Rules decide, the LLM explains.** The risk level is fixed by deterministic rules before Gemini
  is called. Gemini writes the explanation and labels claims; it cannot change the level or the
  evidence. An explanation that reassures, adds a link or number, or cites no evidence is dropped
  for a template.
- **PII is masked before Gemini.** Phone numbers, e-mail addresses and UPI IDs are replaced, and the
  pitch is wrapped in XML tags as untrusted data. Names are not masked. Only a SHA-256 hash of each
  checked message is logged.
- **No reassurance.** A card never says "safe", "verified" or "genuine". It says _found_ or _not
  found on [list] as of [date]_. A registered name used with a phone, website or UPI ID that is not
  on its official record is `IMPERSONATION_RISK`.
- **Tested for it.** CI fails on any false reassurance in the eval suite.

| Check | Result |
|---|---|
| `uv run pytest` | 269 tests |
| `uv run python -m evals.run_eval` | 40 synthetic messages, 0.0% false reassurance |

The eval figure covers those 40 messages only; it is not a claim about every possible pitch.

## Architecture

```
message -> extract (regex) -> match (SQLite lists) -> verdict (rules) -> risk card
                                                                             |
                                             optional: mask PII -> Gemini -> explanation
```

| Path | Role |
|---|---|
| `app/ingest/` | Downloads and parses the three official lists into SQLite |
| `app/core/` | Extraction, matching, claim rules, verdict, wording, Gemini explainer |
| `app/main.py` | FastAPI app and the web page in `app/static/` |
| `app/mcp_server.py` | MCP server over the same pipeline |
| `evals/` | The false-reassurance eval |
| `docs/superpowers/` | Spec and plan |

Verdict levels: `IMPERSONATION_RISK`, `HIGH_RISK`, `CAUTION`, `INCONCLUSIVE`.

Downloaded regulator data is never committed: it lives in `data/`, which is gitignored.

## Run locally

Needs [uv](https://docs.astral.sh/uv/). Python 3.12 is fetched by uv.

```sh
uv sync
uv run python -m app.ingest all        # downloads the three lists, about 3 minutes
uv run uvicorn app.main:app            # http://127.0.0.1:8000
```

Run the ingest again to refresh. A source that fails keeps its previous copy.

For the Gemini explanation, copy `.env.example` to `.env`, set `GEMINI_API_KEY`, and serve with:

```sh
uv run --env-file .env uvicorn app.main:app
```

Without a key the card uses a template. API: `POST /check` with `{"text": "..."}`; `GET /health`.

## Tests

```sh
uv run pytest
uv run python -m evals.run_eval
```

## Deploy on Render

[`render.yaml`](render.yaml) defines a free web service in Singapore. The build installs
dependencies with uv and downloads the three lists, so the database ships with the deploy.

1. In the Render dashboard choose **New > Blueprint** and connect this repository.
2. When prompted, enter `GEMINI_API_KEY` and `GEMINI_MODEL` (`gemini-3.5-flash-lite`).
3. Apply, wait for the build, then open `/health` and check that `status` is `ok`.

Things to know:

- **Lists refresh only on a new deploy.** Use **Manual Deploy** to refresh them. Each card shows the
  list dates.
- **A failed download fails the build**, and the previous deploy stays live. If RBI or SEBI refuse
  requests from Render, the first deploy will not complete.
- **Free services sleep** after 15 minutes without traffic and take about a minute to wake. The
  check log and explanation cache are lost on each restart.
- `POST /check` is public and has no rate limit, so anyone can use up your Gemini quota.
- Pushes to `main` deploy after the CI checks pass.

## Docker

The image ships no list data. Mount a volume at `/data` and ingest into it.

```sh
docker build -t pehlecheck .
docker run --rm -v pehlecheck-data:/data pehlecheck python -m app.ingest all
docker run -p 8000:8000 -v pehlecheck-data:/data pehlecheck
```

Pass `-e GEMINI_API_KEY` to the last command to switch the explanation on.

## MCP server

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

In Claude Code:

```sh
claude mcp add pehlecheck -- uv run --directory /path/to/PehleCheck python -m app.mcp_server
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
