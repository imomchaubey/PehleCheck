import pytest

from app.core.claims import find_red_flags
from app.core.extractor import extract

@pytest.mark.parametrize("text,codes", [
    ("Guaranteed return milega", {"GUARANTEED_RETURN"}),
    ("pakka profit, zero risk", {"GUARANTEED_RETURN"}),
    ("गारंटीड मुनाफा", {"GUARANTEED_RETURN"}),
    ("Returns are not guaranteed", set()),
    ("koi guaranteed return nahi hai", set()),
    ("5% daily", {"UNREALISTIC_RETURN"}),
    ("paisa double in 1 month", {"UNREALISTIC_RETURN"}),
    ("12% p.a.", set()),
    ("apna OTP bhejo", {"CREDENTIAL_REQUEST"}),
    ("AnyDesk install karo", {"CREDENTIAL_REQUEST"}),
    ("demat account hum handle karenge", {"ACCOUNT_HANDLING"}),
    ("withdrawal ke liye pehle tax pay karo", {"ADVANCE_FEE"}),
    ("sirf aaj, last 5 seats", {"URGENCY"}),
    ("VIP group join karo", {"PRIVATE_GROUP"}),
    ("IPO allotment pakka", {"IPO_ALLOTMENT"}),
    ("Kal market band hai", set()),
])
def test_codes(text, codes):
    assert {e.code for e in find_red_flags(text, extract(text))} == codes


@pytest.mark.parametrize("text,codes", [
    ("guaranteed return, koi loss nahi", {"GUARANTEED_RETURN"}),
    ("guaranteed profit no tension", {"GUARANTEED_RETURN"}),
    ("returns guaranteed nahi hai", set()),
    ("Never share your OTP with anyone", set()),
    ("OTP kisi ko mat batana", set()),
    ("OTP bhejo, der mat karo", {"CREDENTIAL_REQUEST"}),
    ("IPO allotment guaranteed", {"IPO_ALLOTMENT"}),
    ("IPO allotment aur guaranteed return", {"IPO_ALLOTMENT", "GUARANTEED_RETURN"}),
    ("https://t.me/demo_tips", {"PRIVATE_GROUP"}),
])
def test_codes_in_context(text, codes):
    assert {e.code for e in find_red_flags(text, extract(text))} == codes


def test_evidence_text_never_quotes_the_pitch():
    (flag,) = find_red_flags("5% daily", extract("5% daily"))
    assert flag.subject == "5% per day" and "5%" not in flag.text
