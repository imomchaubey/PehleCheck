"""All fixed copy, and the words we never use about anyone."""
import re

from app.models import NextStep, RiskLevel

_FORBIDDEN = ("safe", "verified", "genuine", "legit", "legitimate", "trusted", "trustworthy",
              "surakshit", "asli", "bharosemand", "सुरक्षित", "असली", "भरोसेमंद")
# Not \b: a Devanagari vowel sign at the end of a word is not a "word" character.
_WORD = r"[\w\u0900-\u097f]"
_FORBIDDEN_RE = re.compile(rf"(?<!{_WORD})(?:{'|'.join(_FORBIDDEN)})(?!{_WORD})", re.I)

HEADLINES = {
    RiskLevel.IMPERSONATION_RISK:
        "Contact details do not match the official SEBI record. Paise mat bhejiye.",
    RiskLevel.HIGH_RISK: "Strong warning signs. Paise mat bhejiye.",
    RiskLevel.CAUTION: "Warning signs. Pehle official source par check karein.",
    RiskLevel.INCONCLUSIVE:
        "These lists cannot confirm this message. Pehle official source par check karein.",
}

NEXT_STEPS = [
    NextStep(text="Paise bhej diye? Turant 1930 par call karein", url="tel:1930"),
    NextStep(text="Report online fraud", url="https://cybercrime.gov.in"),
    NextStep(text="Complain about a SEBI-registered entity on SEBI SCORES",
             url="https://scores.sebi.gov.in"),
    NextStep(text="Check the UPI ID or bank account on SEBI Check before paying",
             url="https://siportal.sebi.gov.in/intermediary/sebi-check"),
]


def has_forbidden(text: str) -> bool:
    return bool(_FORBIDDEN_RE.search(text))
