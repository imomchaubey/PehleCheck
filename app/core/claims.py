"""Red-flag rules for the claims a pitch makes."""
import re

from app.core.normalize import normalize_text
from app.models import Evidence, Extracted, Severity

_TEXT = {
    "GUARANTEED_RETURN": (Severity.HIGH, "Message promises a guaranteed or risk-free return. "
                          "Registered advisers are not allowed to promise returns."),
    "UNREALISTIC_RETURN": (Severity.HIGH,
                           "Message claims a return far above what markets can deliver."),
    "CREDENTIAL_REQUEST": (Severity.HIGH, "Message asks for an OTP, password or remote-access "
                           "app. Never share these."),
    "ACCOUNT_HANDLING": (Severity.HIGH, "Message offers to handle your demat or trading "
                         "account. Do not hand over your login."),
    "ADVANCE_FEE": (Severity.HIGH, "Message asks for a tax or fee before you can get money."),
    "URGENCY": (Severity.MEDIUM, "Message pushes you to act in a hurry."),
    "PRIVATE_GROUP": (Severity.MEDIUM, "Message asks you to join a private group or channel."),
    "IPO_ALLOTMENT": (Severity.MEDIUM,
                      "Message promises an IPO allotment. Allotment cannot be promised."),
}

_GUARANTEE = re.compile(
    r"guarantee[ds]?\b|guaranty|\b(?:pakka|assured|fixed)\s+(?:profit|returns?|income|munafa|kamai)"
    r"|sure[ -]?shot|\b(?:zero|no)\s+risk|risk[ -]?free|without\s+(?:any\s+)?risk|bina\s+risk"
    r"|100\s*%\s*(?:profit|returns?|sure)|गारंटी|पक्का\s*(?:मुनाफा|रिटर्न|फायदा)"
    r"|बिना\s*(?:जोखिम|रिस्क)")
_CREDENTIAL = re.compile(
    r"\botp\b|any\s?desk|team\s?viewer|quick\s?support|screen\s?shar|password|पासवर्ड|ओटीपी|\bcvv\b"
    r"|\b(?:upi|atm)\s+pin\b|\blogin\s+(?:id|details|credentials)")
_ADVANCE_FEE = re.compile(
    r"\b(?:withdraw\w*|nikal\w*|payout)\b.{0,60}\b(?:tax|fees?|charges?|gst|deposit)\b"
    r"|\b(?:tax|fees?|charges?|gst)\b.{0,60}\b(?:withdraw\w*|nikal\w*)"
    r"|\b(?:processing|release|unlock)\s+(?:fees?|charges?)\b|\badvance\s+(?:fees?|payment)\b")
_OTHERS = {
    "ACCOUNT_HANDLING": re.compile(
        r"\baccount\b.{0,30}\b(?:handl|manage|operate|chala)|\b(?:handl\w*|manage\w*)\b.{0,30}"
        r"\b(?:demat|trading|your|aapka|apka)\s+account|account\s+handling|profit\s+sharing"
        r"|अकाउंट.{0,20}(?:हैंडल|संभाल)"),
    "URGENCY": re.compile(
        r"sirf\s+aaj|aaj\s+hi|only\s+today|today\s+only|\babhi\s+(?:join|call|invest|pay)"
        r"|\blast\s+\d+\s+(?:seats?|slots?|spots?)|limited\s+(?:seats?|slots?|offer|time)"
        r"|\bhurry\b|jaldi\s+(?:karo|karein|join)|offer\s+(?:ends|closing)|आज ही|सिर्फ आज|जल्दी करें"),
    "PRIVATE_GROUP": re.compile(
        r"\b(?:vip|premium)\b.{0,15}\b(?:group|channel)|\bjoin\b.{0,30}\b(?:group|channel)"
        r"|\b(?:whatsapp|telegram)\s+(?:group|channel)|\bt\.me/|telegram\.me/|chat\.whatsapp\.com"
        r"|ग्रुप"),
    "IPO_ALLOTMENT": re.compile(
        r"\bipo\b.{0,30}allot|allot\w*.{0,20}\bipo\b|\b(?:pakka|firm|guaranteed)\s+allot"
        r"|आईपीओ.{0,20}(?:अलॉट|आवंटन)"),
}

_CLAUSE = re.compile(r"[.!?।,;\n]+")
_NEGATION = re.compile(r"(?<!\S)(?:not|no|never|nahi|nahin|नहीं|mat|na|don't|isn't|aren't)(?!\S)")
# "koi loss nahi" reassures; it does not take the promise back.
_NO_WORRY = re.compile(
    r"\b(?:no|nahi|nahin)\s+(?:loss|risk|tension)\b|\b(?:loss|risk|tension)\s+(?:nahi|nahin)\b")
_RETURN_WORD = re.compile(r"return|profit|income|munafa|kamai|मुनाफा|रिटर्न")
_THRESHOLDS = {"day": 1, "week": 3, "month": 5, "year": 30}


def _negated(clause: str, match: re.Match) -> bool:
    before = clause[:match.start()].split()[-4:]
    after = clause[match.end():].split()[1 if clause[match.end():][:1].strip() else 0:][:4]
    nearby = _NO_WORRY.sub(" ", f"{' '.join(before)} | {' '.join(after)}")
    return bool(_NEGATION.search(nearby))


def _stated(pattern: re.Pattern, text: str, skip=None) -> bool:
    """True if the pattern appears somewhere it is not being denied."""
    for clause in _CLAUSE.split(text):
        if skip and skip(clause):
            continue
        if any(not _negated(clause, m) for m in pattern.finditer(clause)):
            return True
    return False


def _unrealistic(ex: Extracted) -> str | None:
    for claim in ex.return_claims:
        if claim.multiplier is not None and claim.multiplier >= 2:
            return f"{claim.multiplier:g}x" + (f" in a {claim.period}" if claim.period else "")
        if claim.percent is not None and claim.period and claim.percent >= _THRESHOLDS[claim.period]:
            return f"{claim.percent:g}% per {claim.period}"
    return None


def find_red_flags(text: str, ex: Extracted) -> list[Evidence]:
    text = normalize_text(text).lower()
    found: dict[str, str | None] = {}

    def about_allotment(clause: str) -> bool:
        return bool(_OTHERS["IPO_ALLOTMENT"].search(clause)) and not _RETURN_WORD.search(clause)

    if _stated(_GUARANTEE, text, skip=about_allotment):
        found["GUARANTEED_RETURN"] = None
    if subject := _unrealistic(ex):
        found["UNREALISTIC_RETURN"] = subject
    if _stated(_CREDENTIAL, text):
        found["CREDENTIAL_REQUEST"] = None
    if _stated(_ADVANCE_FEE, text):
        found["ADVANCE_FEE"] = None
    found |= {code: None for code, pattern in _OTHERS.items() if pattern.search(text)}
    return [Evidence(code=code, severity=_TEXT[code][0], text=_TEXT[code][1], subject=subject)
            for code, subject in found.items()]
