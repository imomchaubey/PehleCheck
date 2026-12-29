import sqlite3
from datetime import date, datetime, timezone
from hashlib import sha256

from app.core.claims import find_red_flags
from app.core.extractor import extract
from app.core.matcher import match
from app.core.verdict import build_card
from app.db import list_status
from app.models import EvidenceCard


def check_text(conn: sqlite3.Connection, text: str, explainer=None,
               today: date | None = None, lookup: bool = False) -> EvidenceCard:
    ex = extract(text)
    card = build_card(ex, match(conn, text, ex, lookup), find_red_flags(text, ex),
                      list_status(conn), today or date.today())
    with conn:  # only the hash of the message is kept
        conn.execute(
            "insert into checks(input_hash, risk_level, reason_codes, created_at)"
            " values (?, ?, ?, ?)",
            (sha256(text.encode("utf-8", "surrogatepass")).hexdigest(), card.risk_level.value,
             ",".join(e.code for e in card.evidence),
             datetime.now(timezone.utc).isoformat()))
    return explainer.explain(conn, text, card) if explainer else card
