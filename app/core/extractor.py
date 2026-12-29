"""Regex extraction and PII masking. Both work on normalised text."""
import re
from urllib.parse import urlsplit

from app.config import is_shared_host
from app.core.normalize import normalize_text
from app.models import Extracted, ReturnClaim

_REG = re.compile(r"(?<![A-Z0-9])IN([AHZP])[ -]?(\d(?:[ -]?\d){8})(?![A-Z0-9])", re.I)
_BAD_REG = re.compile(r"(?<![A-Z0-9])IN[AHZP][ -]?\d{4,}", re.I)

_SCHEME_URL = re.compile(r"(?:https?://|(?<![\w.@-])www\.)[^\s<>\"'।]+", re.I)
_TLDS = ("com|in|co|org|net|io|app|me|info|biz|xyz|online|site|live|club|vip|top|pro|shop|trade|cc|uk|us"
         "|icu|finance|store|exchange|capital|money|fund|trading|markets|market|fx|vc|ai|ltd|group"
         "|world|tech|space|website|fun|buzz|link|click|help|support|news|cloud|digital|network"
         "|global|services|company|solutions|investments|financial|forex|broker")
# The lookahead stops "alpari.com.evil.example" from being read as "alpari.com".
_BARE_URL = re.compile(
    rf"(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:{_TLDS})(?![\w-]|\.[a-z0-9])(?:/[^\s<>\"'।]*)?", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
_UPI = re.compile(r"[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9]+(?![\w-]|\.\w)")
# What people put between the digits of a number.
_SEP = r"[ .\-()/]{0,3}"
_PHONE = re.compile(rf"(?<!\d)(\+?91{_SEP}|0{_SEP})?([1-9](?:{_SEP}\d){{9}})(?!\d)")
_OTHER_NUMBER = re.compile(rf"\+?\d(?:{_SEP}\d){{7,}}")

_PATH_HANDLE = re.compile(
    r"(?<![\w.-])(t\.me|telegram\.me|instagram\.com)/(\+?[A-Za-z0-9_.-]+)", re.I)
_AT_HANDLE = re.compile(
    r"\b(telegram|insta(?:gram)?)\b[^@\n]{0,20}?(?<![\w.])@([A-Za-z0-9_.]{3,})", re.I)

_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|pratishat|प्रतिशत)", re.I)
_TIMES = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:x\b|times\b|guna\b|गुना)", re.I)
_WORD_TIMES = re.compile(r"\b(double|triple)\b|(डबल|दोगुना)", re.I)
# "10000 lagao 50000 pao", "invest 10,000 get 50,000"
_PUT_GET = (
    re.compile(r"(\d[\d,]*)\s*(?:rs\.?|rupees|₹|/-)?\s*(?:lagao|lagaye|lagaiye|lagaaye)\b\D{0,25}?"
               r"(\d[\d,]*)\s*(?:rs\.?|₹)?\s*(?:pao|paao|paye|kamao|milega|milenge|lo)\b", re.I),
    re.compile(r"\binvest\s+(?:rs\.?\s*|₹\s*)?(\d[\d,]*)\D{0,25}?\bget\s+(?:rs\.?\s*|₹\s*)?"
               r"(\d[\d,]*)", re.I),
)
_MONEY = re.compile(
    r"paisa|paise|money|return|profit|amount|invest|capital|fund|\brs\b|₹|पैसा|पैसे|मुनाफ", re.I)
# A percentage that is a price cut or a market fall, not a promise.
_NOT_A_RETURN = re.compile(r"\b(?:off|discount|sale|cashback|gir|gira|gire|down|fell|fall|falls)\b", re.I)
_PERIODS = {
    "day": r"\b(?:daily|days?|din|roz|rozana)\b|रोज|दिन",
    "week": r"\b(?:weekly|weeks?|hafta|hafte)\b|हफ्त|सप्ताह",
    "month": r"\b(?:monthly|months?|mahina|mahine)\b|\bp\.m\.|महीन|माह(?!ौ)",
    "year": r"\b(?:yearly|annual|annually|years?|saal)\b|\bp\.a\.|साल",
}


def _unique(items):
    return list(dict.fromkeys(items))


def _host(url: str) -> str | None:
    url = url.replace("\\", "/")  # browsers read a backslash as a slash
    try:
        host = urlsplit(url if "://" in url else f"//{url}").hostname
    except ValueError:
        return None
    # Stop at the first character no host can hold: "firm.in,join", "firm.in👉".
    valid = re.match(r"[\w.-]+", host or "")
    if not valid:
        return None
    host = valid[0].strip(".-_")
    if is_shared_host(host):
        return None
    host = host.removeprefix("www.")
    return host if "." in host else None


def _take(pattern: re.Pattern, text: str) -> tuple[list[str], str]:
    """Return the matches and the text with them blanked, so later patterns skip them."""
    found = [m.group(0) for m in pattern.finditer(text)]
    return found, pattern.sub(" ", text)


def _phone(match: re.Match) -> str | None:
    digits = re.sub(r"\D", "", match[2])
    # Without +91 or 0 only mobile ranges count, so large amounts are left alone.
    return digits if match[1] or digits[0] in "6789" else None


def _period(text: str, start: int, end: int) -> tuple[str | None, int]:
    """The nearest time word within 25 characters, and how many of them ("5 days")."""
    offset = max(0, start - 25)
    window = text[offset:end + 25]
    nearest = []
    for period, pattern in _PERIODS.items():
        for m in re.finditer(pattern, window, re.I):
            gap = max(start - (offset + m.end()), (offset + m.start()) - end, 0)
            count = re.search(r"(?<![\d.%])(\d{1,3})\s*$", window[:m.start()])
            nearest.append((gap, period, int(count[1]) or 1 if count else 1))
    if not nearest:
        return None, 1
    _, period, span = min(nearest)
    return period, span


def _return_claims(text: str) -> list[ReturnClaim]:
    found = []

    def add(match, **values):
        period, span = _period(text, *match.span())
        found.append((match.start(), ReturnClaim(period=period, span=span, **values)))

    def near(pattern, match, reach):
        return pattern.search(text[max(0, match.start() - reach):match.end() + reach])

    for m in _PERCENT.finditer(text):
        if not near(_NOT_A_RETURN, m, 20):
            add(m, percent=float(m[1]))
    for m in _TIMES.finditer(text):
        if near(_MONEY, m, 40):  # not "2 times a day"
            add(m, multiplier=float(m[1]))
    for m in _WORD_TIMES.finditer(text):
        # "double check" is not a promise: require money or a time span nearby.
        if _period(text, *m.span())[0] or near(_MONEY, m, 40):
            add(m, multiplier=3 if (m[1] or "").lower() == "triple" else 2)
    for pattern in _PUT_GET:
        for m in pattern.finditer(text):
            put, get = (int(n.replace(",", "")) for n in m.groups())
            if put and get / put >= 2:
                add(m, multiplier=round(get / put, 2))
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


def _mask_numbers(text: str) -> str:
    text = _PHONE.sub(lambda m: "[PHONE]" if _phone(m) else m[0], text)
    # Foreign, landline and account numbers.
    return _OTHER_NUMBER.sub("[PHONE]", text)


def mask_pii(text: str) -> str:
    text = _EMAIL.sub("[EMAIL]", normalize_text(text))
    text = _UPI.sub("[UPI]", text)
    # SEBI registration numbers are public: mask only what lies between them.
    out, last = [], 0
    for reg in _REG.finditer(text):
        out += [_mask_numbers(text[last:reg.start()]), reg[0]]
        last = reg.end()
    return "".join([*out, _mask_numbers(text[last:])])
