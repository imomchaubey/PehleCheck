from datetime import date, datetime
from enum import Enum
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
    span: int = 1  # "in 5 days" is period "day", span 5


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


class EntityHit(BaseModel):
    source_key: str
    entity_id: int
    name: str
    reg_no: str | None = None
    valid_until: date | None = None
    via: Literal["reg_no", "name_exact", "name_fuzzy", "domain", "phone"]
    score: float
    weak: bool = False  # the name is also ordinary words


class ContactCheck(BaseModel):
    kind: Literal["phone", "domain", "upi", "email", "handle"]
    value: str
    status: Literal["match", "mismatch", "no_record", "confirm_on_sebi_check"]


class MatchResult(BaseModel):
    hits: list[EntityHit] = []
    contacts: list[ContactCheck] = []
    reg_nos_not_found: list[str] = []
    reg_nos_not_checked: list[str] = []
    impersonation: bool = False


class RiskLevel(str, Enum):
    IMPERSONATION_RISK = "IMPERSONATION_RISK"
    HIGH_RISK = "HIGH_RISK"
    CAUTION = "CAUTION"
    INCONCLUSIVE = "INCONCLUSIVE"


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    INFO = "info"


class Evidence(BaseModel):
    code: str
    severity: Severity
    text: str  # our own wording only
    subject: str | None = None  # names and values from the pitch or the lists
    list_name: str | None = None
    list_date: date | None = None
    source_url: str | None = None


class NextStep(BaseModel):
    text: str
    url: str


class EvidenceCard(BaseModel):
    risk_level: RiskLevel
    headline: str
    evidence: list[Evidence]
    next_steps: list[NextStep]
    lists: list[ListStatus]
    explanation: str
    explanation_source: Literal["template", "llm"] = "template"
    llm_claims: list[str] = []
