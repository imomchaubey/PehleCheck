from datetime import date

import pytest

from app.core.normalize import normalize_name
from app.db import list_status, replace_list
from app.models import ParsedList, Record

D = date(2026, 1, 1)


def test_schema_tables(conn):
    names = {r["name"] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert {"sources", "entities", "identifiers", "checks", "llm_cache"} <= names


def test_checks_has_no_text_column(conn):
    cols = {r["name"] for r in conn.execute("pragma table_info(checks)")}
    assert cols == {"id", "input_hash", "risk_level", "reason_codes", "created_at"}


def test_replace_list_swaps_old_rows(conn):
    replace_list(conn, "rbi_alert", ParsedList(list_date=D, records=[Record(name="Old Fx")]))
    replace_list(conn, "rbi_alert", ParsedList(list_date=D, records=[Record(name="New Fx")]))
    assert [r["name"] for r in conn.execute("select name from entities")] == ["New Fx"]


def test_empty_or_partial_list_rejected_and_old_kept(conn):
    replace_list(conn, "rbi_alert", ParsedList(list_date=D, records=[Record(name="Old Fx")]))
    for bad in (ParsedList(list_date=D, records=[]),
                ParsedList(list_date=D, records=[Record(name="A")], total=50)):
        with pytest.raises(ValueError):
            replace_list(conn, "rbi_alert", bad)
    assert conn.execute("select name from entities").fetchone()["name"] == "Old Fx"


def test_unloaded_sources_reported(conn):
    assert [s.loaded for s in list_status(conn)] == [False, False, False]


@pytest.mark.parametrize("raw,norm", [
    ("Suryodaya Demo Advisors Private Limited", "suryodaya demo advisors"),
    ("Neelkanth  Demo-Wealth, LLP.", "neelkanth demo wealth"),
    ("Demo Pvt. Ltd.", "demo"),
    ("सुरक्षा निवेश", "सुरक्षा निवेश"),
])
def test_normalize_name(raw, norm):
    assert normalize_name(raw) == norm
