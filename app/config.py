import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str


_SEBI = "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&intmId="
SEBI_INTM_IDS = {"sebi_ia": 13, "sebi_ra": 14}
SEBI_AJAX_URL = "https://www.sebi.gov.in/sebiweb/ajax/other/getintmfpiinfo.jsp"

SOURCES = {
    s.key: s
    for s in (
        Source("rbi_alert", "RBI Alert List",
               "https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=4235"),
        Source("sebi_ia", "SEBI Investment Advisers list", f"{_SEBI}{SEBI_INTM_IDS['sebi_ia']}"),
        Source("sebi_ra", "SEBI Research Analysts list", f"{_SEBI}{SEBI_INTM_IDS['sebi_ra']}"),
    )
}

# Hosts anyone can publish on: never evidence that a link belongs to a firm.
GENERIC_HOSTS = frozenset({
    "t.me", "www.t.me", "chat.t.me",
    "telegram.me", "www.telegram.me", "chat.telegram.me",
    "wa.me", "www.wa.me", "chat.wa.me",
    "whatsapp.com", "www.whatsapp.com", "chat.whatsapp.com",
    "instagram.com", "www.instagram.com", "chat.instagram.com",
    "facebook.com", "www.facebook.com", "chat.facebook.com",
    "youtube.com", "www.youtube.com", "chat.youtube.com",
    "play.google.com", "apps.apple.com",
})

# Platforms and regulators a firm may link to; subdomains included.
SHARED_HOSTS = frozenset({
    "whatsapp.com", "wa.me", "t.me", "telegram.me", "instagram.com", "facebook.com",
    "youtube.com", "youtu.be", "linkedin.com", "x.com", "twitter.com", "forms.gle",
    "play.google.com", "apps.apple.com",
    "sebi.gov.in", "smartodr.in", "rbi.org.in", "cybercrime.gov.in", "nseindia.com", "bseindia.com",
})


def is_shared_host(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in SHARED_HOSTS | GENERIC_HOSTS)


FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com",
    "rediffmail.com", "icloud.com",
    # Also seen in the live SEBI lists, or common in India.
    "yahoo.in", "yahoo.co.uk", "ymail.com", "rocketmail.com", "live.com", "live.in",
    "outlook.in", "msn.com", "me.com", "googlemail.com", "zohomail.in", "zohomail.com",
    "protonmail.com", "proton.me", "aol.com", "mail.com", "rediff.com",
})

GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"


def db_path() -> Path:
    return Path(os.getenv("PEHLECHECK_DB") or "data/pehlecheck.db")


def gemini_api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or None

RAW_DIR = Path("data/raw")
