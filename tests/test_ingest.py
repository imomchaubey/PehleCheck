from datetime import date
from urllib.parse import parse_qs

import httpx
import pytest

from app import db
from app.db import replace_list
from app.ingest import __main__ as cli
from app.ingest import fetch, rbi, sebi
from tests.conftest import read


def test_rbi_parse():
    p = rbi.parse(read("rbi_alert.html"))
    assert p.list_date == date(2025, 11, 19)
    assert [(r.name, r.domains) for r in p.records] == [
        ("Zorvex FX", ["zorvexfx.example"]),
        ("Trade Nimbus", ["tradenimbus.example"]),
        ("Quiko Trade", [])]


def test_sebi_parse():
    p = sebi.parse_page(read("sebi_ia.html"))
    assert (p.list_date, p.total, len(p.records)) == (date(2026, 12, 29), 3, 3)
    a, b, c = p.records
    assert (a.reg_no, a.phones, a.emails, a.domains, a.valid_until) == (
        "INA999999001", ["9999900001"], ["help@suryodayademo.example"], ["suryodayademo.example"], None)
    assert (b.phones, b.domains) == ([], [])          # missing phone, free-mail domain
    assert c.valid_until == date(2024, 1, 1)


def test_later_pages_need_no_date_header():
    first = read("sebi_ia.html")
    later = read("sebi_ra.html").split("</p>", 2)[2]
    p = sebi.parse_pages([first, later])
    assert (p.list_date, p.total, len(p.records)) == (date(2026, 12, 29), 3, 4)


def test_layout_change_raises():
    for parse in (rbi.parse, sebi.parse_page):
        with pytest.raises(ValueError):
            parse("<html>maintenance</html>")


def test_short_crawl_not_loaded(conn):   # total says 3, only one page's worth kept
    p = sebi.parse_page(read("sebi_ia.html"))
    p.records.pop()
    with pytest.raises(ValueError):
        replace_list(conn, "sebi_ia", p)


def test_fetch_sebi_pages_through_all_records(tmp_path):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, text="<p>1 to 25 of 60 records</p>")

    pages = fetch.fetch_sebi(13, transport=httpx.MockTransport(handler), pause=0, raw_dir=tmp_path)
    assert len(pages) == 3
    assert [r.method for r in requests] == ["GET", "POST", "POST"]
    form = parse_qs(requests[2].content.decode(), keep_blank_values=True)
    assert (form["nextValue"], form["doDirect"], form["next"], form["intmId"]) == (
        ["2"], ["2"], ["n"], ["13"])
    # SEBI answers "530 BLOCKED" to paging calls that lack these.
    assert requests[1].headers["referer"] == str(requests[0].url)
    assert requests[1].headers["x-requested-with"] == "XMLHttpRequest"
    assert sorted(f.name for f in (tmp_path / "sebi_ia").iterdir()) == ["1.html", "2.html", "3.html"]


def test_fetch_rbi_saves_raw_page(tmp_path):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<p>rbi</p>"))
    assert fetch.fetch_rbi(transport=transport, raw_dir=tmp_path) == "<p>rbi</p>"
    assert (tmp_path / "rbi_alert" / "1.html").read_text(encoding="utf-8") == "<p>rbi</p>"


def test_cli_loads_the_rest_when_one_source_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PEHLECHECK_DB", str(tmp_path / "cli.db"))

    def broken():
        raise httpx.ConnectError("down")

    monkeypatch.setattr(fetch, "fetch_rbi", broken)
    monkeypatch.setattr(fetch, "fetch_sebi",
                        lambda intm_id: [read("sebi_ia.html" if intm_id == 13 else "sebi_ra.html")])
    assert cli.main(["all"]) == 1
    out = capsys.readouterr().out
    assert "sebi_ia: 3 rows as of 2026-12-29" in out and "rbi_alert: FAILED" in out
    loaded = [s.loaded for s in db.list_status(db.connect(tmp_path / "cli.db"))]
    assert loaded == [False, True, True]


@pytest.mark.parametrize("domain", [
    "yahoo.in", "ymail.com", "live.com", "live.in", "outlook.in", "zohomail.in",
    "protonmail.com", "me.com", "mail.com", "rediff.com",
])
def test_free_mail_domain_is_not_a_website(domain):
    html = read("sebi_ia.html").replace("suryodayademo&#46;example", domain)
    assert sebi.parse_page(html).records[0].domains == []
