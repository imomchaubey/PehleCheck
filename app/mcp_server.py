"""MCP tools over the same pipeline. No explainer: the calling assistant writes its own prose."""
from mcp.server import MCPServer

from app import config, db
from app.core.claims import find_red_flags
from app.core.extractor import extract
from app.core.pipeline import check_text
from app.core.wording import NEXT_STEPS
from app.models import Evidence, Severity

mcp = MCPServer("pehlecheck")


@mcp.tool()
def verify_entity(name: str | None = None, reg_no: str | None = None, phone: str | None = None,
                  url: str | None = None, upi: str | None = None) -> dict:
    """Check a name, SEBI registration number, phone, URL or UPI ID against the RBI Alert List
    and SEBI adviser and analyst lists. Results never confirm an entity or that a sender is who
    they claim to be; report them as found or not found on a list as of its date."""
    link = url
    if url and url.strip() and "://" not in url:
        link = f"https://{url.strip()}"  # otherwise an unusual ending is not read as a link
    fields = [f.strip() for f in (name, reg_no, phone, link, upi) if f and f.strip()]
    if not fields:
        raise ValueError("Give at least one of name, reg_no, phone, url or upi.")
    text = "\n".join(fields)
    conn = db.connect(config.db_path())
    try:
        card = check_text(conn, text, lookup=True)
    finally:
        conn.close()
    # Say so when a supplied value could not be read, so "not found" is not taken to cover it.
    supplied = (("registration number", reg_no, lambda x: x.reg_nos + x.malformed_reg_nos),
                ("phone number", phone, lambda x: x.phones),
                ("web address", url and link, lambda x: x.domains),
                ("UPI ID", upi, lambda x: x.upi_ids))
    for kind, value, read in supplied:
        if value and value.strip() and not read(extract(value)):
            card.evidence.append(Evidence(
                code="NOT_COMPARED", severity=Severity.INFO, subject=url if kind == "web address" else value,
                text=f"Not checked: this value could not be compared as a {kind}."))
    return card.model_dump(mode="json")


@mcp.tool()
def check_claims(text: str) -> dict:
    """Find red-flag claims in an investment pitch. This checks wording only, not any official
    list; results never confirm an offer, and no flags does not mean there is no risk."""
    flags = find_red_flags(text, extract(text))
    return {
        "red_flags": [flag.model_dump(mode="json") for flag in flags],
        "next_steps": [step.model_dump() for step in NEXT_STEPS],
        "note": "Claim rules only. No official list was checked.",
    }


@mcp.tool()
def list_freshness() -> list[dict]:
    """The date and size of each loaded official list. Lists can be out of date.
    Being listed or not listed can never confirm anyone."""
    conn = db.connect(config.db_path())
    try:
        return [status.model_dump(mode="json") for status in db.list_status(conn)]
    finally:
        conn.close()


if __name__ == "__main__":
    mcp.run()
