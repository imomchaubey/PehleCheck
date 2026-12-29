"""Regression cases from the final whole-branch review."""
import json
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import db, mcp_server
from app.core.extractor import extract, mask_pii
from app.core.llm_explainer import GeminiExplainer
from app.core.pipeline import check_text
from app.db import replace_list
from app.models import ParsedList, Record
from tests.conftest import load_fixtures

D = date(2026, 12, 29)
SURYA = "Suryodaya Demo Advisors "


def build(conn):
    load_fixtures(conn)
    rbi = [("Zorvex FX", "zorvexfx.example"), ("Olymp Trade", "olymptrade.example"),
           ("OctaFX", "octaindia.example"), ("XM", "xm.example"), ("Binomo", "binomoidr.example"),
           ("IQ Option", "iq-option.example"), ("Mini Trade", None)]
    replace_list(conn, "rbi_alert", ParsedList(list_date=D, records=[
        Record(name=n, domains=[d] if d else []) for n, d in rbi]))
    official = {"phones": ["9999900001"], "domains": ["suryodayademo.example"],
                "emails": ["help@suryodayademo.example"]}
    replace_list(conn, "sebi_ia", ParsedList(list_date=D, records=[
        Record(name="Suryodaya Demo Advisors Private Limited", reg_no="INA999999001", **official),
        *(Record(name=n, phones=["9999900022"])
          for n in ("Independent Advisors", "Index Research", "Explicit", "Rohit"))]))


@pytest.fixture
def wide(conn):
    build(conn)
    return conn


def card(conn, text):
    return check_text(conn, text, today=date(2026, 12, 30))


def codes(c):
    return {e.code for e in c.evidence}


# C1: listed platforms written another way
@pytest.mark.parametrize("text,level", [
    ("Olymptrade join karo", "HIGH_RISK"),
    ("Octa FX se kamao", "HIGH_RISK"),
    ("IQOption app", "HIGH_RISK"),
    ("XM par account kholo", "HIGH_RISK"),
    ("https://octafx.com", "CAUTION"),
    ("https://binomo.com", "CAUTION"),
    ("iqoption.com par aao", "CAUTION"),
])
def test_rbi_name_variants(wide, text, level):
    c = card(wide, text)
    assert c.risk_level == level
    assert any(e.code == "LIST_FOUND" and e.list_name == "RBI Alert List" for e in c.evidence)


@pytest.mark.parametrize("text", ["size xm ki shirt", "alpari.com.evil.example"])
def test_rbi_variants_do_not_overreach(wide, text):
    assert "LIST_FOUND" not in codes(card(wide, text))


# C2: a nearby "no" must not erase the claim
@pytest.mark.parametrize("text,code", [
    ("Guaranteed return milega tension mat lo", "GUARANTEED_RETURN"),
    ("Guaranteed return no investment needed", "GUARANTEED_RETURN"),
    ("Risk free trading no experience required", "GUARANTEED_RETURN"),
    ("guaranteed profit with no hidden charges", "GUARANTEED_RETURN"),
    ("No doubt guaranteed returns", "GUARANTEED_RETURN"),
    ("OTP bhejo der mat karo", "CREDENTIAL_REQUEST"),
    ("tension mat lo OTP bhej do", "CREDENTIAL_REQUEST"),
])
def test_unrelated_negation_does_not_suppress(wide, text, code):
    assert code in codes(card(wide, text))


# C3: formatting tricks
@pytest.mark.parametrize("phone", [
    "9\ufe0f\u20e3" * 5 + "7\ufe0f\u20e3" * 5, "WhatsApp9999977777", "99999.77777",
    "(99999) 77777", "99999\u201177777", "99999\u201377777", "*99999* *77777*", "99999/77777",
])
def test_disguised_phone_is_read_and_masked(wide, phone):
    assert card(wide, SURYA + phone).risk_level == "IMPERSONATION_RISK"
    assert not re.search(r"\d{4}", mask_pii(f"call {phone} now"))


def test_masking_keeps_reg_no_next_to_a_phone():
    masked = mask_pii("INA999999001 9999977777")
    assert "INA999999001" in masked and "9999977777" not in masked


@pytest.mark.parametrize("link", [
    "suryodaya.icu", "suryodaya.finance", "suryodaya.store", "suryodaya.uk",
    "https://evil.example\\@suryodayademo.example",
])
def test_disguised_link_is_still_a_mismatch(wide, link):
    assert card(wide, SURYA + link).risk_level == "IMPERSONATION_RISK"


@pytest.mark.parametrize("link", [
    "*https://zorvexfx.example*", "_https://zorvexfx.example_", "https://zorvexfx.example\U0001F449join",
    "https://zorvexfx.example,join", "*zorvexfx.in*",
])
def test_rbi_link_with_decoration(wide, link):
    assert extract(link).domains in (["zorvexfx.example"], ["zorvexfx.in"])


@pytest.mark.parametrize("text", [
    "\u0262\u1d1c\u1d00\u0280\u1d00\u0274\u1d1b\u1d07\u1d07\u1d05 return",
    "\U0001F176\U0001F184\U0001F170\U0001F181\U0001F170\U0001F17D\U0001F183\U0001F174\U0001F174 return",
])
def test_styled_words(wide, text):
    assert "GUARANTEED_RETURN" in codes(card(wide, text))


# I1: say "not checked" about what was not compared
@pytest.mark.parametrize("contact", ["surya.vip@gmail.example", "telegram pe @surya_vip"])
def test_other_contacts_of_a_named_firm(wide, contact):
    assert card(wide, SURYA + contact).risk_level == "CAUTION"


@pytest.mark.parametrize("text", ["pay abc@ybl", "mail a@b.example", "telegram pe @abc_tips"])
def test_uncompared_values_are_reported(wide, text):
    (item,) = [e for e in card(wide, text).evidence if e.code == "NOT_COMPARED"]
    assert item.text.startswith("Not checked: ")


def test_portfolio_manager_number_is_not_checked(wide):
    assert "REG_NO_NOT_CHECKED" in codes(card(wide, "reg INP000001234"))


def test_official_phone_alone_is_found(wide):
    c = card(wide, "9999900001")
    assert any(e.code == "LIST_FOUND" for e in c.evidence) and c.risk_level == "INCONCLUSIVE"


@pytest.mark.parametrize("field,value", [
    ("phone", "1800 22 7575"), ("reg_no", "000012345"), ("upi", "abc"), ("url", "nonsense"),
])
def test_mcp_reports_values_it_cannot_read(tmp_path, monkeypatch, field, value):
    build(db.connect(tmp_path / "m.db"))
    monkeypatch.setenv("PEHLECHECK_DB", str(tmp_path / "m.db"))
    result = mcp_server.verify_entity(**{field: value})
    assert any(e["code"] == "NOT_COMPARED" and e["subject"] == value for e in result["evidence"])


# I2: disclaimers and everyday text
@pytest.mark.parametrize("text", [
    "guaranteed nhi hai", "We cannot guarantee returns", "We can't guarantee profit",
    "We don\u2019t offer guaranteed returns", "We do not provide any kind of guaranteed returns",
    "Returns are *not* guaranteed", "SEBI warns: beware of guaranteed returns schemes",
    "fixed income securities", "Risk-free rate 7%", "Dawai 2 times a day leni hai",
    "Company ka revenue 3x in 5 years", "Nifty 5% gir gaya is month",
    "Sale: 50% off this month", "Forgot password? Reset karo", "bank account manage karna seekho",
    "paisa double in 9 years",
])
def test_everyday_text_is_not_flagged(wide, text):
    assert card(wide, text).risk_level == "INCONCLUSIVE"


# I3: regulator and platform links
@pytest.mark.parametrize("link", [
    "https://scores.sebi.gov.in", "www.sebi.gov.in", "https://smartodr.in",
    "https://api.whatsapp.com/send?phone=919999900001", "https://youtu.be/abc",
    "https://www.linkedin.com/in/x", "https://x.com/abc", "https://m.facebook.com/abc",
])
def test_common_links_do_not_mean_impersonation(wide, link):
    assert card(wide, SURYA + "9999900001 " + link).risk_level != "IMPERSONATION_RISK"


# I4: ordinary words that are also registered names
@pytest.mark.parametrize("text", [
    "Meeting with my financial advisor Rohit tomorrow, call 9999977777",
    "I am doing index research for college, call me 9999977777",
    "Always consult independent advisors before investing. https://blog.example/x",
    "SEBI ne explicit rule banaya hai, details https://news.example/x",
])
def test_ordinary_words_are_only_a_caution(wide, text):
    assert card(wide, text).risk_level == "CAUTION"


def test_ordinary_rbi_phrase_is_only_a_caution(wide):
    assert card(wide, "Aaj ek mini trade liya").risk_level == "CAUTION"


# I5: common return promises
@pytest.mark.parametrize("text", [
    "Invest 10,000 get 50,000 in 7 days", "10000 lagao 50000 pao 7 din mein",
    "15% profit in 5 days", "20% returns p.m.", "हर माह 20% रिटर्न", "Rs 5000 roz kamao",
    "guarenteed return", "gauranteed returns",
])
def test_common_promises(wide, text):
    assert card(wide, text).risk_level == "HIGH_RISK"


# I6: no silent truncation
def test_page_does_not_cut_long_pastes():
    assert "maxlength" not in Path("app/static/index.html").read_text(encoding="utf-8")


# I7: the model may not reassure
@pytest.mark.parametrize("words", [
    "Aap befikar invest kar sakte hain, koi fraud nahi hai", "real aur reliable firm hai",
    "SEBI approved hai, paisa laga sakte hain", "safely invest karein", "bharosa kar sakte hain",
    "Details https://evil.example par dekhein", "Is number 9999977777 par call karein",
])
def test_reassuring_explanations_are_rejected(wide, words):
    reply = json.dumps({"explanation": words, "claims": [], "cited": ["GUARANTEED_RETURN"]})
    client = SimpleNamespace(models=SimpleNamespace(
        generate_content=lambda **kwargs: SimpleNamespace(text=reply)))
    out = GeminiExplainer(client, "m").explain(wide, "x", card(wide, "guaranteed return"))
    assert out.explanation_source == "template"
