"""Red-flag rules for the claims a pitch makes."""
import re
from dataclasses import dataclass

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
    # also "guarenteed", "gauranteed", "garantee", "guranteed"
    r"\b(?:guar|gaur|gar|gur)[ae]?nte+[ds]?|guaranty"
    r"|\b(?:pakka|assured)\s+(?:profit|returns?|income|munafa|kamai)|\bfixed\s+(?:profit|returns?)"
    r"|sure[ -]?shot|\b(?:zero|no)\s+risk|risk[ -]?free(?!\s+rate)|without\s+(?:any\s+)?risk"
    r"|bina\s+risk|100\s*%\s*(?:profit|returns?|sure)|गारंटी|पक्का\s*(?:मुनाफा|रिटर्न|फायदा)"
    r"|बिना\s*(?:जोखिम|रिस्क)")
_CREDENTIAL_NOUN = re.compile(
    r"\botp\b|password|पासवर्ड|ओटीपी|\bcvv\b|\b(?:upi|atm)\s+pin\b|\blogin\s+(?:id|details|credentials)")
# A password is only asked for if something is to be done with it.
_HAND_OVER = re.compile(r"\b(?:bhej\w*|send|share|bata\w*|dena|dijiye|do|de|give|enter|tell)\b|भेज|बता")
_REMOTE_APP = re.compile(r"any\s?desk|team\s?viewer|quick\s?support|screen\s?shar")
_ADVANCE_FEE = re.compile(
    r"\b(?:withdraw\w*|nikal\w*|payout)\b.{0,60}\b(?:tax|fees?|charges?|gst|deposit)\b"
    r"|\b(?:tax|fees?|charges?|gst)\b.{0,60}\b(?:withdraw\w*|nikal\w*)"
    r"|\b(?:processing|release|unlock)\s+(?:fees?|charges?)\b|\badvance\s+(?:fees?|payment)\b")
_DAILY_PAY = re.compile(
    r"\b(?:roz|rozana|daily|per day|har din)\b.{0,20}\b(?:kama\w*|earn)\b"
    r"|\b(?:kama\w*|earn)\b.{0,20}\b(?:roz|rozana|daily|per day|har din)\b")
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
_HINDI_NOT = frozenset("nahi nahin nhi nai नहीं".split())


@dataclass(frozen=True)
class Denial:
    """How a claim is denied: a negator that reaches it through nothing but filler words."""
    before: frozenset
    before_filler: frozenset
    after: frozenset
    after_filler: frozenset


def _words(text: str) -> frozenset:
    return frozenset(text.split())


_NOT_PROMISED = Denial(
    _words("not never cannot can't don't doesn't isn't aren't no beware"),
    _words("any kind of a provide provides offer offers give gives promise promises we the such "
           "type be is are can will do"),
    _HINDI_NOT | {"not"},
    _words("return returns profit income munafa ka ki ke koi is are hai hota hoti hote the "
           "रिटर्न मुनाफा"))
_NOT_ASKED = Denial(
    _words("never not don't no mat na"),
    _words("share your anyone with do give tell send enter please apna apni aapka the any ever bank"),
    _HINDI_NOT | _words("mat na never"),
    _words("kisi ko kabhi bhi apna your with anyone otp password pin cvv"))
_NO_FEE = Denial(
    _words("no never not zero don't"),
    _words("need to pay any advance extra the is there do we charge koi"),
    _HINDI_NOT | {"not"},
    _words("is hai ka koi ki"))
_RETURN_WORD = re.compile(r"return|profit|income|munafa|kamai|मुनाफा|रिटर्न")
_THRESHOLDS = {"day": 1, "week": 3, "month": 5, "year": 30}
_YEARS = {"day": 1 / 365, "week": 1 / 52, "month": 1 / 12, "year": 1}


def _reaches(words: list[str], negators: frozenset, filler: frozenset) -> bool:
    for word in words[:6]:
        if word in negators:
            return True
        if word not in filler:
            return False
    return False


def _denied(clause: str, match: re.Match, denial: Denial) -> bool:
    before = clause[:match.start()].split()
    rest = clause[match.end():]
    after = rest.split()[1 if rest[:1].strip() else 0:]  # skip the rest of a matched word
    return (_reaches(before[::-1], denial.before, denial.before_filler)
            or _reaches(after, denial.after, denial.after_filler))


def _stated(pattern: re.Pattern, text: str, denial: Denial, needs=None) -> bool:
    """True if the pattern appears somewhere it is not being denied."""
    for clause in _CLAUSE.split(text):
        if needs and not needs(clause):
            continue
        if any(not _denied(clause, m, denial) for m in pattern.finditer(clause)):
            return True
    return False


def _unrealistic(ex: Extracted) -> str | None:
    for claim in ex.return_claims:
        if claim.period:
            span = f"{claim.span} {claim.period}s" if claim.span > 1 else f"a {claim.period}"
        if claim.multiplier is not None and claim.multiplier >= 2:
            # Doubling over years is what deposits do.
            if not claim.period or claim.span * _YEARS[claim.period] < 3:
                return f"{claim.multiplier:g}x" + (f" in {span}" if claim.period else "")
        if (claim.percent is not None and claim.period
                and claim.percent / claim.span >= _THRESHOLDS[claim.period]):
            per = f"per {claim.period}" if claim.span == 1 else f"in {span}"
            return f"{claim.percent:g}% {per}"
    return None


_LESSON = re.compile(r"\b(?:seekh\w*|sikh\w*|learn|khud)\b")


def find_red_flags(text: str, ex: Extracted) -> list[Evidence]:
    text = normalize_text(text).lower()
    found: dict[str, str | None] = {}

    def about_allotment(clause: str) -> bool:
        return bool(_OTHERS["IPO_ALLOTMENT"].search(clause)) and not _RETURN_WORD.search(clause)

    if _stated(_GUARANTEE, text, _NOT_PROMISED, needs=lambda c: not about_allotment(c)):
        found["GUARANTEED_RETURN"] = None
    amounts = re.sub(r"(?<=\d),(?=\d)", "", text)
    if subject := _unrealistic(ex):
        found["UNREALISTIC_RETURN"] = subject
    elif any(re.search(r"\d{3}", c) and _DAILY_PAY.search(c) for c in _CLAUSE.split(amounts)):
        found["UNREALISTIC_RETURN"] = "a fixed daily income"
    if (_stated(_CREDENTIAL_NOUN, text, _NOT_ASKED, needs=_HAND_OVER.search)
            or _stated(_REMOTE_APP, text, _NOT_ASKED)):
        found["CREDENTIAL_REQUEST"] = None
    if _stated(_ADVANCE_FEE, text, _NO_FEE):
        found["ADVANCE_FEE"] = None
    for code, pattern in _OTHERS.items():
        # "account manage karna seekho" is a lesson, not an offer.
        if any(pattern.search(c) and not (code == "ACCOUNT_HANDLING" and _LESSON.search(c))
               for c in _CLAUSE.split(text)) or (code == "PRIVATE_GROUP" and pattern.search(text)):
            found[code] = None
    return [Evidence(code=code, severity=_TEXT[code][0], text=_TEXT[code][1], subject=subject)
            for code, subject in found.items()]
