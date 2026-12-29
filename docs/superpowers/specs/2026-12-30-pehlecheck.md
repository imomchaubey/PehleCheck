# PehleCheck spec (1-day MVP first, then multi-week expansion)

## What PehleCheck Does
A Hinglish-first investment-scam verification tool (FastAPI web app + API + MCP server) that takes a WhatsApp/Telegram investment pitch, extracts entities (names, SEBI reg numbers INA/INH/INZ, phone numbers, URLs, UPI IDs, Telegram/Instagram handles, return claims), and checks them against official Indian regulator lists (starting with RBI Alert List and SEBI IA/RA lists for the MVP).

## Core Architecture & Non-Negotiable Rules
1. Rules decide, LLM explains: Deterministic regex + SQLite matching + rule-based verdict engine decide the risk level. The LLM (Google Gemini free tier, cached in SQLite) ONLY extracts unstructured Hinglish claims and writes short, source-cited explanations.
2. Zero false-reassurance: NEVER output "safe", "verified", or "genuine". Always output "found / not found on [List Name] as of [Date]" with a link to the official source, plus next steps (1930 helpline, cybercrime.gov.in, SEBI SCORES, SEBI Check).
3. Impersonation check: If a name matches a registered SEBI entity, but the phone/URL/UPI in the pitch does NOT match that entity's official record, flag IMPERSONATION_RISK.
4. Legal & Git hygiene: Never commit raw downloaded SEBI/NSE/RBI data to Git. Keep raw files in `data/raw/` (gitignored) and use synthetic test fixtures in `tests/fixtures/` for pytest.
5. Privacy & Security: Mask phone numbers and emails before any LLM call; store SHA-256 input hashes (never raw user text); wrap untrusted pitch text in XML tags to prevent prompt injection.

## Tech Stack (Windows + Python)
- Python 3.11+, uv (or venv), FastAPI, Pydantic v2, SQLite (MVP), rapidfuzz, pytest, `google-genai` SDK, MCP Python SDK.
- Simple single-page HTML/JS frontend served by FastAPI.
- Dockerfile + GitHub Actions CI running pytest and a 40-message eval suite.

## 1-Day MVP Scope (Build This First)
1. Project setup: `CLAUDE.md`, `.gitignore`, folder structure, SQLite schema (`sources`, `entities`, `identifiers`, `checks`).
2. Ingestion parsers for RBI Alert List & SEBI IA/RA lists (with synthetic fixtures for testing).
3. Regex entity extractor + PII masker (`app/core/extractor.py`).
4. Exact + fuzzy matcher, impersonation detector, red-flag claim rules, and `EvidenceCard` verdict engine (`app/core/matcher.py`, `app/core/verdict.py`).
5. Cached Gemini Hinglish explainer (`app/core/llm_explainer.py`, mocked in pytest).
6. FastAPI endpoints (`POST /check`, `GET /health`) + minimal web UI.
7. 40-message synthetic eval script (`evals/run_eval.py`) verifying 0% false-reassurance rate.
8. MCP server (`app/mcp_server.py` with `verify_entity`, `check_claims`, `list_freshness`), Dockerfile, and GitHub Actions CI.
