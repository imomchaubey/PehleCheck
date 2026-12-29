from datetime import date
from hashlib import sha256

import pytest

from app.core.pipeline import check_text
from app.core.wording import has_forbidden


@pytest.fixture
def card(loaded_conn):
    return lambda text: check_text(loaded_conn, text, today=date(2026, 12, 30))

@pytest.mark.parametrize("text,level", [
    ("Suryodaya Demo Advisors, call 9999977777", "IMPERSONATION_RISK"),
    ("Suryodaya Demo Advisors 9999977777 guaranteed return", "IMPERSONATION_RISK"),
    ("https://zorvexfx.example", "HIGH_RISK"),
    ("SEBI reg INA999999999", "HIGH_RISK"),
    ("SEBI reg INA12345", "HIGH_RISK"),
    ("5% daily", "HIGH_RISK"),
    ("Suryodaya Demo Advisors 9999900001 guaranteed return", "HIGH_RISK"),
    ("SEBI reg INZ999999001", "CAUTION"),
    ("VIP group join karo", "CAUTION"),
    ("Arohi Demo Planner", "CAUTION"),                       # registration expired
    ("Suryodaya Demo Advisors 9999900001", "INCONCLUSIVE"),
    ("hello", "INCONCLUSIVE"),
])
def test_levels(card, text, level):
    c = card(text)
    assert c.risk_level == level and len(c.next_steps) == 4

def test_list_wording(card):
    texts = [e.text for e in card("hello").evidence]
    assert any(t.startswith("Not found on RBI Alert List as of 19 Nov 2025") for t in texts)
    assert any(t.startswith("Found on RBI Alert List as of 19 Nov 2025")
               for t in [e.text for e in card("https://zorvexfx.example").evidence])

def test_unloaded_lists_say_not_checked(conn):
    c = check_text(conn, "hello")
    joined = " ".join(e.text for e in c.evidence)
    assert joined.count("Not checked: ") == 3 and "Not found" not in joined

def test_all_copy_is_clean(card):
    for t in ("hello", "Suryodaya Demo Advisors 9999900001", "https://zorvexfx.example"):
        c = card(t)
        assert not any(map(has_forbidden, [c.headline, c.explanation, *(e.text for e in c.evidence),
                                           *(s.text for s in c.next_steps)]))

def test_forbidden_words():
    for t in ("Totally SAFE", "is verified", "genuine hai", "surakshit hai", "यह सुरक्षित है", "legit firm"):
        assert has_forbidden(t)
    assert not has_forbidden("Not found on RBI Alert List")

def test_only_hash_stored(loaded_conn):
    check_text(loaded_conn, "secret pitch 9999977777")
    row = dict(loaded_conn.execute("select * from checks").fetchone())
    assert row["input_hash"] == sha256(b"secret pitch 9999977777").hexdigest()
    assert "9999977777" not in str(row)


@pytest.mark.parametrize("text,level", [
    ("Zorvx FX join karo", "CAUTION"),                      # RBI name, misspelt
    ("pay demo@validhdfc", "CAUTION"),                      # still to be confirmed
])
def test_more_levels(card, text, level):
    assert card(text).risk_level == level


def test_every_sebi_found_says_it_proves_nothing_about_the_sender(card):
    found = [e for e in card("Suryodaya Demo Advisors").evidence if e.code == "LIST_FOUND"]
    assert found[0].subject == "Suryodaya Demo Advisors Private Limited"
    assert found[0].text == ("Found on SEBI Investment Advisers list as of 29 Dec 2026. "
                             "This does not show that the sender is this entity.")
    assert found[0].source_url.startswith("https://www.sebi.gov.in/")


def test_names_from_pitch_and_lists_stay_out_of_evidence_text(card):
    c = card("Suryodaya Demo Advisors 9999977777 INA999999999")
    assert not any("Suryodaya" in e.text or "99999" in e.text for e in c.evidence)


def test_missing_reg_no_uses_the_fixed_list_wording(card):
    (item,) = [e for e in card("SEBI reg INA999999999").evidence if e.code == "REG_NO_NOT_FOUND"]
    assert item.text.startswith("Not found on SEBI Investment Advisers list as of 29 Dec 2026")
