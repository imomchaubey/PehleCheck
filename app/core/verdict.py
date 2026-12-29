"""Turn matches and red flags into an EvidenceCard. Rules alone decide the level."""
from datetime import date

from app.core.wording import HEADLINES, NEXT_STEPS
from app.models import (Evidence, EvidenceCard, Extracted, ListStatus, MatchResult, RiskLevel,
                        Severity)

_KIND = {"phone": "phone number", "domain": "website", "upi": "UPI ID",
         "email": "e-mail address", "handle": "Telegram or Instagram account"}
_REG_LISTS = {"INA": "sebi_ia", "INH": "sebi_ra"}


def _date(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def _list_item(status: ListStatus, result: MatchResult) -> Evidence:
    source = {"list_name": status.name, "source_url": status.url}
    if not status.loaded:
        return Evidence(code="LIST_NOT_CHECKED", severity=Severity.INFO,
                        text=f"Not checked: {status.name} is not loaded", **source)
    source["list_date"] = status.list_date
    where = f"{status.name} as of {_date(status.list_date)}"
    hits = [h for h in result.hits if h.source_key == status.key]
    rbi = status.key == "rbi_alert"
    if not hits:
        note = " Absence from this list does not mean RBI authorisation." if rbi else ""
        return Evidence(code="LIST_NOT_FOUND", severity=Severity.INFO,
                        text=f"Not found on {where}.{note}", **source)
    severity, note = Severity.INFO, " This does not show that the sender is this entity."
    if rbi:
        exact = any(h.via != "name_fuzzy" and not h.weak for h in hits)
        severity = Severity.HIGH if exact else Severity.MEDIUM
        note = "" if exact else (" A name or link in the message resembles a listed one; "
                                 "it may not be the same.")
    return Evidence(code="LIST_FOUND", severity=severity, text=f"Found on {where}.{note}",
                    subject="; ".join(h.name for h in hits[:3]), **source)


def build_card(ex: Extracted, result: MatchResult, flags: list[Evidence],
               lists: list[ListStatus], today: date) -> EvidenceCard:
    evidence: list[Evidence] = []
    by_key = {s.key: s for s in lists}

    for contact in result.contacts:
        if contact.status not in ("mismatch", "no_record"):
            continue
        kind = _KIND[contact.kind]
        code, severity = "CONTACT_MISMATCH", Severity.HIGH
        if contact.kind in ("email", "handle"):
            code, severity = "CONTACT_NOT_ON_RECORD", Severity.MEDIUM
            text = f"This {kind} is not on the official SEBI record of the named entity."
        elif not result.impersonation:  # the only name matched is ordinary words
            code, severity = "NAME_MAY_BE_ORDINARY_WORDS", Severity.MEDIUM
            text = (f"Words in this message are also a listed entity's name, and this {kind} "
                    "is not on its record.")
        elif contact.status == "mismatch":
            text = f"This {kind} does not match the official SEBI record of the named entity."
        else:
            text = (f"The official SEBI record has no {kind} to compare, "
                    f"so this {kind} is not on that record.")
        evidence.append(Evidence(code=code, severity=severity, text=text, subject=contact.value))

    compared = {c.value for c in result.contacts}
    for kind, values in (("email", ex.emails), ("handle", ex.handles), ("upi", ex.upi_ids)):
        evidence += [
            Evidence(code="NOT_COMPARED", severity=Severity.INFO, subject=value,
                     text=f"Not checked: this {_KIND[kind]} is not compared with any list.")
            for value in values
            if value not in compared and not (kind == "upi" and value.split("@")[1].startswith("valid"))
        ]

    for reg_no in result.reg_nos_not_found:
        status = by_key[_REG_LISTS[reg_no[:3]]]
        evidence.append(Evidence(
            code="REG_NO_NOT_FOUND", severity=Severity.HIGH,
            text=(f"Not found on {status.name} as of {_date(status.list_date)}: "
                  "this registration number."),
            subject=reg_no, list_name=status.name, list_date=status.list_date,
            source_url=status.url))
    evidence += [Evidence(code="REG_NO_MALFORMED", severity=Severity.HIGH,
                          text="This is not a valid SEBI registration number format.", subject=r)
                 for r in ex.malformed_reg_nos]
    evidence += [Evidence(code="REG_NO_NOT_CHECKED", severity=Severity.MEDIUM,
                          text="Not checked: the list for this registration number is not loaded.",
                          subject=r)
                 for r in result.reg_nos_not_checked]

    expired = [h for h in result.hits if h.valid_until and h.valid_until < today]
    evidence += [Evidence(code="REGISTRATION_EXPIRED", severity=Severity.MEDIUM,
                          text=f"The registration on the SEBI record ended on {_date(h.valid_until)}.",
                          subject=h.name, source_url=by_key[h.source_key].url)
                 for h in expired]
    evidence += [Evidence(code="UPI_CONFIRM", severity=Severity.MEDIUM,
                          text="Confirm this UPI ID on SEBI Check before paying.", subject=upi)
                 for upi in ex.upi_ids if upi.split("@")[1].startswith("valid")]

    evidence += flags
    evidence += [_list_item(status, result) for status in lists]

    severities = {e.severity for e in evidence}
    if result.impersonation:
        level = RiskLevel.IMPERSONATION_RISK
    elif Severity.HIGH in severities:
        level = RiskLevel.HIGH_RISK
    elif Severity.MEDIUM in severities:
        level = RiskLevel.CAUTION
    else:
        level = RiskLevel.INCONCLUSIVE

    evidence.sort(key=lambda e: list(Severity).index(e.severity))
    headline = HEADLINES[level]
    return EvidenceCard(
        risk_level=level, headline=headline, evidence=evidence,
        next_steps=list(NEXT_STEPS), lists=lists,
        explanation=" ".join([headline, *(e.text for e in evidence if e.severity == Severity.HIGH)]))
