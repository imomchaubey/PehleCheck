import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from app.config import SOURCES
from app.core.normalize import normalize_name
from app.models import ListStatus, ParsedList

SCHEMA = """
create table if not exists sources(
    key text primary key, list_date text not null, fetched_at text not null,
    row_count integer not null);
create table if not exists entities(
    id integer primary key, source_key text not null, name text not null,
    name_norm text not null, reg_no text, valid_until text);
create index if not exists entities_reg_no on entities(reg_no);
create index if not exists entities_name_norm on entities(name_norm);
create table if not exists identifiers(
    entity_id integer not null references entities(id) on delete cascade,
    kind text not null check (kind in ('phone', 'email', 'domain')),
    value text not null);
create index if not exists identifiers_entity on identifiers(entity_id);
create table if not exists checks(
    id integer primary key, input_hash text not null, risk_level text not null,
    reason_codes text not null, created_at text not null);
create table if not exists llm_cache(
    key text primary key, response_json text not null, created_at text not null);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("pragma foreign_keys = on")
    conn.executescript(SCHEMA)
    return conn


def replace_list(conn: sqlite3.Connection, source_key: str, parsed: ParsedList) -> int:
    """Swap in a new copy of one list; an empty or short copy leaves the old one."""
    count = len(parsed.records)
    if not count or (parsed.total is not None and count < parsed.total):
        raise ValueError(f"{source_key}: incomplete list ({count} of {parsed.total} records)")
    with conn:
        conn.execute("delete from entities where source_key = ?", (source_key,))
        for r in parsed.records:
            entity_id = conn.execute(
                "insert into entities(source_key, name, name_norm, reg_no, valid_until)"
                " values (?, ?, ?, ?, ?)",
                (source_key, r.name, normalize_name(r.name), r.reg_no,
                 r.valid_until.isoformat() if r.valid_until else None),
            ).lastrowid
            conn.executemany(
                "insert into identifiers(entity_id, kind, value) values (?, ?, ?)",
                [(entity_id, kind, value)
                 for kind, values in (("phone", r.phones), ("email", r.emails), ("domain", r.domains))
                 for value in values],
            )
        conn.execute(
            "insert or replace into sources(key, list_date, fetched_at, row_count)"
            " values (?, ?, ?, ?)",
            (source_key, parsed.list_date.isoformat(),
             datetime.now(timezone.utc).isoformat(), count),
        )
    return count


def list_status(conn: sqlite3.Connection) -> list[ListStatus]:
    rows = {r["key"]: r for r in conn.execute("select * from sources")}
    statuses = []
    for source in SOURCES.values():
        row = rows.get(source.key)
        statuses.append(ListStatus(
            key=source.key, name=source.name, url=source.url, loaded=row is not None,
            list_date=date.fromisoformat(row["list_date"]) if row else None,
            fetched_at=datetime.fromisoformat(row["fetched_at"]) if row else None,
            row_count=row["row_count"] if row else 0,
        ))
    return statuses
