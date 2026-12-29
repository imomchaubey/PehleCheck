from datetime import date

import pytest

from app import db
from app.core.extractor import extract
from app.core.matcher import match
from app.db import replace_list
from app.models import ParsedList, Record

D = date(2026, 1, 1)


@pytest.fixture
def m(loaded_conn):
    return lambda text: match(loaded_conn, text, extract(text))

SURYA = "Suryodaya Demo Advisors"

def test_rbi_by_domain_and_subdomain(m):
    for url in ("https://zorvexfx.example/join", "https://in.zorvexfx.example"):
        assert [(h.name, h.via) for h in m(url).hits] == [("Zorvex FX", "domain")]

def test_lookalike_host_is_not_a_domain_hit(m):
    assert m("https://zorvexfx.example.evil.example").hits == []

def test_exact_and_fuzzy_name(m):
    assert m("Join Zorvex FX today").hits[0].via == "name_exact"
    assert m("Suryodya Demo Advisors se judiye").hits[0].via == "name_fuzzy"

def test_unrelated_text_has_no_hits(m):
    assert m("Kal milte hain, chai pe trade ki baat karenge").hits == []

@pytest.mark.parametrize("contact,flag", [
    ("9999900001", False),                          # official phone
    ("https://suryodayademo.example", False),
    ("pay demo.ia@validhdfc", False),
    ("9999977777", True),
    ("9999900001 ya 9999977777", True),             # real phone plus scammer's
    ("https://suryodaya-vip.example", True),
    ("pay surya@ybl", True),
    ("", False),
])
def test_impersonation(m, contact, flag):
    assert m(f"{SURYA} {contact}").impersonation is flag

def test_impersonation_via_reg_no_only(m):
    assert m("SEBI INA999999001, call 9999977777").impersonation

def test_no_record_still_flags(m):
    r = m("Neelkanth Demo Wealth, call 9999977777")
    assert r.impersonation and r.contacts[0].status == "no_record"

def test_official_landline_with_joined_numbers(conn):
    replace_list(conn, "sebi_ia", ParsedList(list_date=D, records=[
        Record(name="Joined Demo Firm", phones=["99999000019999900002"])]))
    t = "Joined Demo Firm 9999900002"
    assert not match(conn, t, extract(t)).impersonation

def test_reg_no_outcomes(m, tmp_path):
    assert m("INA999999999").reg_nos_not_found == ["INA999999999"]
    assert m("INZ999999001").reg_nos_not_checked == ["INZ999999001"]
    empty = db.connect(tmp_path / "empty.db")                   # nothing loaded
    r = match(empty, "INA999999001", extract("INA999999001"))
    assert (r.reg_nos_not_found, r.reg_nos_not_checked) == ([], ["INA999999001"])


def run(conn, records, text, source="sebi_ia"):
    replace_list(conn, source, ParsedList(list_date=D, records=records))
    return match(conn, text, extract(text))


@pytest.mark.parametrize("registered,pitch", [
    ("Asha Demo (Proprietor : Kiran Demo Advisors)", "Asha Demo se judiye"),
    ("Asha Demo (Proprietor : Kiran Demo Advisors)", "Kiran Demo Advisors se judiye"),
    ("SHRI ASHA DEMO PROPRIETOR M/S KIRAN DEMO RESEARCH", "Kiran Demo Research"),
    ("Asha Demo, proprietor of M/s Kiran Demo Advisors", "Kiran Demo Advisors"),
    ("Kiran Demo Advisors (India) Private Limited", "Kiran Demo Advisors"),
])
def test_proprietor_and_bracket_names(conn, registered, pitch):
    assert [h.name for h in run(conn, [Record(name=registered)], pitch).hits] == [registered]


@pytest.mark.parametrize("pitch,found", [
    ("Rohit bhai ko call karo 9999977777", False),
    ("Rohit, SEBI registered, call 9999977777", True),
])
def test_one_word_adviser_name_needs_sebi_context(conn, pitch, found):
    assert bool(run(conn, [Record(name="Rohit")], pitch).hits) is found


def test_one_word_rbi_name_needs_no_context(conn):
    assert run(conn, [Record(name="Alpari")], "Alpari pe trade karo", "rbi_alert").hits


def test_name_inside_a_link_is_not_a_name_match(conn):
    r = run(conn, [Record(name="Alpari")], "https://alpari.com@evil.example", "rbi_alert")
    assert r.hits == []


def test_fuzzy_match_needs_every_word_to_be_close(conn):
    # "saath trade" scores 91.7 against "samarth trade" as a whole string.
    r = run(conn, [Record(name="Samarth Trade")], "hamare saath trade karo")
    assert r.hits == []


def test_prop_trader_is_not_read_as_proprietor(conn):
    r = run(conn, [Record(name="Smart Prop Trader")], "naya smart phone lo", "rbi_alert")
    assert r.hits == []
