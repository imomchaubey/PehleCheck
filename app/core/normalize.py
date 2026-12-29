import re
import unicodedata

_SUFFIX = re.compile(r"(?: (?:private|pvt|limited|ltd|llp))+$")


def normalize_name(name: str) -> str:
    """Lowercase words only, without the company-type suffix."""
    # Keep marks (M): dropping them would break Devanagari words apart.
    kept = "".join(
        c if unicodedata.category(c)[0] in "LMN" else " "
        for c in unicodedata.normalize("NFKC", name).lower()
    )
    return _SUFFIX.sub("", " ".join(kept.split()))


_LETTER_NAME = re.compile(
    r"(?:SMALL CAPITAL|(?:NEGATIVE )?(?:SQUARED|CIRCLED) LATIN CAPITAL LETTER) ([A-Z])$")
_EDGE_UNDERSCORE = re.compile(r"(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])")


def _plain(c: str, category: str) -> str:
    if category == "Nd":
        return str(unicodedata.decimal(c))
    if category == "Pd" or c == "\u2212":
        return "-"
    if c in "\u2018\u2019":
        return "'"
    if ord(c) > 127 and category[0] in "LS":
        styled = _LETTER_NAME.search(unicodedata.name(c, ""))
        if styled:
            return styled[1].lower()
    return c


def normalize_text(text: str) -> str:
    """Undo the tricks that hide numbers: styled letters, zero-width characters, other digits."""
    out = []
    for c in unicodedata.normalize("NFKC", text):
        category = unicodedata.category(c)
        # Zero-width and bidi controls, emoji variation selectors, the keycap box.
        if category == "Cf" or "\ufe00" <= c <= "\ufe0f" or c == "\u20e3":
            continue
        out.append(_plain(c, category))
    # WhatsApp bold, strike and italics.
    return _EDGE_UNDERSCORE.sub("", "".join(out).replace("*", "").replace("~", ""))
