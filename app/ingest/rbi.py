import re
from datetime import datetime
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from app.config import GENERIC_HOSTS
from app.models import ParsedList, Record

_DATE = re.compile(r"Updated as on\s+([A-Za-z]+ \d{1,2}, \d{4})")


def _domains(cell_text: str) -> list[str]:
    found = []
    for token in re.split(r"[\s,;]+", cell_text):
        if "." not in token:
            continue
        host = urlsplit(token if "://" in token else f"//{token}").hostname or ""
        host = host.strip(".").removeprefix("www.")
        if "." in host and host not in GENERIC_HOSTS and host not in found:
            found.append(host)
    return found


def parse(html: str) -> ParsedList:
    soup = BeautifulSoup(html, "html.parser")
    date_match = _DATE.search(soup.get_text(" "))
    records = []
    for row in soup.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) != 3 or not cells[0].get_text(strip=True).rstrip(".").isdigit():
            continue
        name = " ".join(cells[1].get_text(" ").split())
        if name:
            records.append(Record(name=name, domains=_domains(cells[2].get_text(" "))))
    if not date_match or not records:
        raise ValueError("RBI Alert List page layout not recognised")
    list_date = datetime.strptime(date_match[1], "%B %d, %Y").date()
    return ParsedList(list_date=list_date, records=records)
