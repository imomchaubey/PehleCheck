import asyncio

import pytest

from app import db, mcp_server
from app.db import replace_list
from app.models import ParsedList, Record
from tests.conftest import load_fixtures


@pytest.fixture(autouse=True)
def loaded(tmp_path, monkeypatch):
    path = tmp_path / "mcp.db"
    conn = db.connect(path)
    load_fixtures(conn)
    conn.close()
    monkeypatch.setenv("PEHLECHECK_DB", str(path))
    return path


def test_tool_names_and_descriptions():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert {t.name for t in tools} == {"verify_entity", "check_claims", "list_freshness"}
    assert all("never confirm" in t.description for t in tools)


def test_verify_entity_flags_impersonation():
    card = mcp_server.verify_entity(name="Suryodaya Demo Advisors", phone="9999977777")
    assert card["risk_level"] == "IMPERSONATION_RISK"


def test_verify_entity_needs_a_field():
    with pytest.raises(ValueError):
        mcp_server.verify_entity()
    with pytest.raises(ValueError):
        mcp_server.verify_entity(name="  ")


def test_verify_entity_finds_a_one_word_adviser(loaded):
    conn = db.connect(loaded)
    replace_list(conn, "sebi_ia", ParsedList(list_date="2026-12-29", records=[Record(name="Rohit")]))
    conn.close()
    card = mcp_server.verify_entity(name="Rohit", phone="9999977777")
    assert card["risk_level"] == "IMPERSONATION_RISK"


def test_verify_entity_reads_a_url_with_any_ending():
    card = mcp_server.verify_entity(name="Suryodaya Demo Advisors", url="suryodaya.trading")
    assert card["risk_level"] == "IMPERSONATION_RISK"


def test_check_claims():
    result = mcp_server.check_claims("5% daily")
    assert [e["code"] for e in result["red_flags"]] == ["UNREALISTIC_RETURN"]
    assert len(result["next_steps"]) == 4 and "No official list was checked" in result["note"]


def test_list_freshness():
    assert [s["loaded"] for s in mcp_server.list_freshness()] == [True, True, True]
