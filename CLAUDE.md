# PehleCheck

Investment-pitch risk checker. Spec and plan: `docs/superpowers/`.

## Non-negotiable rules
1. Rules decide the risk level; the LLM only explains and extracts claim labels.
2. Never output "safe", "verified" or "genuine". Say "found / not found on [list] as of [date]", with the official link and next steps.
3. A registered name with a phone, URL or UPI that is not on its official record is `IMPERSONATION_RISK`.
4. Never commit downloaded regulator data. It stays in `data/raw/` (gitignored). Tests use synthetic fixtures only.
5. Mask phones, e-mails and UPI IDs before any LLM call; store only SHA-256 input hashes; wrap pitch text in XML tags.

## Commands
- Test: `uv run pytest`
- Ingest: `uv run python -m app.ingest all`
- Serve: `uv run uvicorn app.main:app`
- Eval: `uv run python -m evals.run_eval`
