"""Regex extraction and PII masking. Both work on normalised text."""
import re
from urllib.parse import urlsplit

from app.config import GENERIC_HOSTS
from app.core.normalize import normalize_text
from app.models import Extracted, ReturnClaim

_REG = re.compile(r"(?<![A-Z0-9])IN([AHZ])[ -]?(\d(?:[ -]?\d){8})(?![A-Z0-9])", re.I)
_BAD_REG = re.compile(r"(?<![A-Z0-9])IN[AHZ][ -]?\d{4,}", re.I)

_SCHEME_URL = re.compile(r"(?:https?://|(?<![\w.@-])www\.)[^\s<>\"'।]+", re.I)
_TLDS = "com|in|co|org|net|io|app|me|info|biz|xyz|online|site|live|club|vip|top|pro|shop|trade|cc"
# The lookahead stops "alpari.com.evil.example" from being read as "alpari.com".
_BARE_URL = re.compile(
    rf"(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:{_TLDS})(?![\w-]|\.[a-z0-9])(?:/[^\s<>\"'।]*)?", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
_UPI = re.compile(r"[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9]+(?![\w-]|\.\w)")
_PHONE = re.compile(r"(?<![A-Za-z0-9])(\+?91[ -]?|0[ -]?)?([1-9](?:[ -]?\d){9})(?!\d)")
_OTHER_NUMBER = re.compile(r"(?<![A-Za-z0-9])\+?\d(?:[ -]?\d){7,}")

_PATH_HANDLE = re.compile(
    r"(?<![\w.-])(t\.me|telegram\.me|instagram\.com)/(\+?[A-Za-z0-9_.-]+)", re.I)
_AT_HANDLE = re.compile(
    r"\b(telegram|insta(?:gram)?)\b[^@\n]{0,20}?(?<![\w.])@([A-Za-z0-9_.]{3,})", re.I)

_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|pratishat|प्रतिशत)", re.I)
_TIMES = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:x\b|times\b|guna\b|गुना)", re.I)
_WORD_TIMES = re.compile(r"\b(double|triple)\b|(डबल|दोगुना)", re.I)
_MONEY = re.compile(
    r"paisa|paise|money|return|profit|amount|invest|capital|fund|\brs\b|₹|पैसा|पैसे|मुनाफ", re.I)
_PERIODS = {
    "day": r"\b(?:daily|day|din|roz|rozana)\b|रोज|दिन",
    "week": r"\b(?:weekly|week|hafta|hafte)\b|हफ्त|सप्ताह",
    "month": r"\b(?:monthly|month|mahina|mahine)\b|महीन",
    "year": r"\b(?:yearly|annual|annually|year|saal)\b|\bp\.a\.|साल",
}


def _unique(items):
    return list(dict.fromkeys(items))


def _host(url: str) -> str | None:
    try:
        host = urlsplit(url if "://" in url else f"//{url}").hostname
    except ValueError:
        return None
    if not host or host in GENERIC_HOSTS:
        return None
    host = host.strip(".").removeprefix("www.")
    return host if "." in host and host not in GENERIC_HOSTS else None


def _take(pattern: re.Pattern, text: str) -> tuple[list[str], str]:
    """Return the matches and the text with them blanked, so later patterns skip them."""
    found = [m.group(0) for m in pattern.finditer(text)]
    return found, pattern.sub(" ", text)


def _phone(match: re.Match) -> str | None:
    digits = re.sub(r"\D", "", match[2])
    # Without +91 or 0 only mobile ranges count, so large amounts are left alone.
    return digits if match[1] or digits[0] in "6789" else None


def _period(text: str, start: int, end: int) -> str | None:
    offset = max(0, start - 25)
    window = text[offset:end + 25]
    nearest = []
    for period, pattern in _PERIODS.items():
        for m in re.finditer(pattern, window, re.I):
            gap = max(start - (offset + m.end()), (offset + m.start()) - end, 0)
            nearest.append((gap, period))
    return min(nearest)[1] if nearest else None


def _return_claims(text: str) -> list[ReturnClaim]:
    found = []
    for m in _PERCENT.finditer(text):
        found.append((m.start(), ReturnClaim(percent=float(m[1]), period=_period(text, *m.span()))))
    for m in _TIMES.finditer(text):
        found.append((m.start(), ReturnClaim(multiplier=float(m[1]), period=_period(text, *m.span()))))
    for m in _WORD_TIMES.finditer(text):
        period = _period(text, *m.span())
        # "double check" is not a promise: require money or a time span nearby.
        if period or _MONEY.search(text[max(0, m.start() - 40):m.end() + 40]):
            multiplier = 3 if (m[1] or "").lower() == "triple" else 2
            found.append((m.start(), ReturnClaim(multiplier=multiplier, period=period)))
    claims = []
    for _, claim in sorted(found, key=lambda item: item[0]):
        if claim not in claims:
            claims.append(claim)
    return claims


def extract(text: str) -> Extracted:
    text = normalize_text(text)
    reg_nos = [f"IN{m[1].upper()}{re.sub(r'[ -]', '', m[2])}" for m in _REG.finditer(text)]
    rest = _REG.sub(" ", text)
    malformed, rest = _take(_BAD_REG, rest)

    urls, no_urls = _take(_SCHEME_URL, rest)
    emails, no_urls = _take(_EMAIL, no_urls)
    upi_ids, no_urls = _take(_UPI, no_urls)
    bare, _ = _take(_BARE_URL, no_urls)
    urls = [u.rstrip(".,;:!?)]}>") for u in urls + bare]

    handles = [
        f"{'instagram' if m[1].lower().startswith('insta') else 'telegram'}:{m[2].rstrip('.')}"
        for m in _PATH_HANDLE.finditer(text) if m[2].lower() not in {"p", "reel", "joinchat"}
    ]
    handles += [
        f"{'instagram' if m[1].lower().startswith('insta') else 'telegram'}:{m[2].rstrip('.')}"
        for m in _AT_HANDLE.finditer(text)
    ]

    # Phones are read from URLs too (wa.me/91...), but not from e-mails or UPI IDs.
    phone_text = _UPI.sub(" ", _EMAIL.sub(" ", rest))
    return Extracted(
        reg_nos=_unique(reg_nos),
        malformed_reg_nos=_unique(re.sub(r"[ -]", "", m).upper() for m in malformed),
        phones=_unique(p for m in _PHONE.finditer(phone_text) if (p := _phone(m))),
        emails=_unique(e.lower() for e in emails),
        urls=_unique(urls),
        domains=_unique(h for u in urls if (h := _host(u))),
        upi_ids=_unique(u.lower() for u in upi_ids),
        handles=_unique(handles),
        return_claims=_return_claims(text),
    )


def mask_pii(text: str) -> str:
    text = _EMAIL.sub("[EMAIL]", normalize_text(text))
    text = _UPI.sub("[UPI]", text)
    text = _PHONE.sub(lambda m: "[PHONE]" if _phone(m) else m[0], text)
    # Foreign, landline and account numbers. A SEBI reg number starts with letters and stays.
    return _OTHER_NUMBER.sub("[PHONE]", text)
