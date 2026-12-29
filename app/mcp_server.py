"""MCP tools over the same pipeline. No explainer: the calling assistant writes its own prose."""
from mcp.server import MCPServer

from app import config, db
from app.core.claims import find_red_flags
from app.core.extractor import extract
from app.core.pipeline import check_text
from app.core.wording import NEXT_STEPS

mcp = MCPServer("pehlecheck")


@mcp.tool()
def verify_entity(name: str | None = None, reg_no: str | None = None, phone: str | None = None,
                  url: str | None = None, upi: str | None = None) -> dict:
    """Check a name, SEBI registration number, phone, URL or UPI ID against the RBI Alert List
    and SEBI adviser and analyst lists. Results never confirm an entity or that a sender is who
    they claim to be; report them as found or not found on a list as of its date."""
    if url and url.strip() and "://" not in url:
        url = f"https://{url.strip()}"  # otherwise an unusual ending is not read as a link
    fields = [f.strip() for f in (name, reg_no, phone, url, upi) if f and f.strip()]
    if not fields:
        raise ValueError("Give at least one of name, reg_no, phone, url or upi.")
    # "SEBI" tells the matcher this is a lookup, so a one-word adviser name counts.
    text = "\n".join(["SEBI", *fields])
    conn = db.connect(config.db_path())
    try:
        return check_text(conn, text).model_dump(mode="json")
    finally:
        conn.close()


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
