from datetime import date, datetime
from typing import Literal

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


class ReturnClaim(BaseModel):
    percent: float | None = None
    multiplier: float | None = None
    period: Literal["day", "week", "month", "year"] | None = None


class Extracted(BaseModel):
    reg_nos: list[str] = []
    malformed_reg_nos: list[str] = []
    phones: list[str] = []
    emails: list[str] = []
    urls: list[str] = []
    domains: list[str] = []
    upi_ids: list[str] = []
    handles: list[str] = []
    return_claims: list[ReturnClaim] = []
