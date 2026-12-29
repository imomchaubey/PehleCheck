import re
from datetime import date, datetime

from bs4 import BeautifulSoup

from app.config import FREE_MAIL_DOMAINS, GENERIC_HOSTS
from app.models import ParsedList, Record

_DATE = re.compile(r"as on date\s+([A-Za-z]{3} \d{1,2}, \d{4})")
_TOTAL = re.compile(r"\d+\s+to\s+\d+\s+of\s+(\d+)\s+records")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _date(text: str) -> date:
    return datetime.strptime(text, "%b %d, %Y").date()


def _record(card) -> Record | None:
    fields = {}
    for view in card.select("div.card-view"):
        title, value = view.select_one(".title"), view.select_one(".value")
        if title and value:
            fields[" ".join(title.get_text().split())] = " ".join(value.get_text().split())
    if not fields.get("Name"):
        return None
    emails = [e.lower() for e in _EMAIL.findall(fields.get("E-mail", ""))]
    domains = []
    for email in emails:
        domain = email.split("@")[1].removeprefix("www.")
        if domain not in FREE_MAIL_DOMAINS | GENERIC_HOSTS and domain not in domains:
            domains.append(domain)
    # "Feb 16, 2023 - Perpetual" or "Jan 01, 2019 - Jan 01, 2024"
    end = fields.get("Validity", "").partition(" - ")[2].strip()
    return Record(
        name=fields["Name"],
        reg_no=fields.get("Registration No.", "").upper() or None,
        valid_until=_date(end) if re.fullmatch(r"[A-Za-z]{3} \d{1,2}, \d{4}", end) else None,
        phones=re.findall(r"\d{8,}", fields.get("Telephone", "")),
        emails=emails,
        domains=domains,
    )


def _records(soup) -> list[Record]:
    records = [r for card in soup.select("div.card-table") if (r := _record(card))]
    if not records:
        raise ValueError("SEBI page layout not recognised: no records")
    return records


def parse_page(html: str) -> ParsedList:
    soup = BeautifulSoup(html, "html.parser")
    text = " ".join(soup.get_text(" ").split())
    date_match, total_match = _DATE.search(text), _TOTAL.search(text)
    if not date_match or not total_match:
        raise ValueError("SEBI page layout not recognised: no list date or record count")
    return ParsedList(list_date=_date(date_match[1]), records=_records(soup),
                      total=int(total_match[1]))


def parse_pages(pages: list[str]) -> ParsedList:
    first = parse_page(pages[0])
    for page in pages[1:]:
        first.records.extend(_records(BeautifulSoup(page, "html.parser")))
    return first
