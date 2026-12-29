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


def normalize_text(text: str) -> str:
    """Undo the tricks that hide numbers: styled letters, zero-width characters, other digits."""
    out = []
    for c in unicodedata.normalize("NFKC", text):
        category = unicodedata.category(c)
        if category == "Cf":  # zero-width and bidi controls
            continue
        out.append(str(unicodedata.decimal(c)) if category == "Nd" else c)
    return "".join(out)
