from datetime import date, datetime

from pydantic import BaseModel


class Record(BaseModel):
    name: str
    reg_no: str | None = None
    valid_until: date | None = None
    phones: list[str] = []
    emails: list[str] = []
    domains: list[str] = []


class ParsedList(BaseModel):
    list_date: date
    records: list[Record]
    total: int | None = None


class ListStatus(BaseModel):
    key: str
    name: str
    url: str
    loaded: bool
    list_date: date | None = None
    fetched_at: datetime | None = None
    row_count: int = 0
