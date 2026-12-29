"""Match a pitch against the loaded lists and compare its contact details."""
import re
import sqlite3

from rapidfuzz import fuzz, process

from app.core.normalize import normalize_name, normalize_text
from app.models import ContactCheck, EntityHit, Extracted, MatchResult

_REG_LISTS = {"INA": "sebi_ia", "INH": "sebi_ra"}
_PRIORITY = {"reg_no": 0, "domain": 1, "name_exact": 2, "name_fuzzy": 3, "phone": 4}
# Bare "prop" only counts right after a bracket: "Smart Prop Trader" is a whole name.
_PROPRIETOR = re.compile(
    r"(?:\b(?:sole\s+)?(?:proprietor\b|prop\.)|(?<=\()\s*prop\b)(?:\s+of\b)?", re.I)
_TITLE = re.compile(r"^\W*(?:(?:shri|smt|mr|mrs|ms)\b\.?\s+|m/s\.?\s*)+", re.I)
_REGULATOR_TALK = re.compile(
    r"\bsebi\b|सेबी|regist|advis[eo]r|research|analyst|\bIN[AH]\s?\d", re.I)
# A name made only of these (or of one word) is also something people just say.
_ORDINARY = frozenset(
    "independent index just research advisor advisors adviser advisers advisory investment "
    "investments financial finance capital wealth market markets trade trading money smart stock "
    "stocks equity share shares the indicators best value growth profit india mini dream trust "
    "gate".split())
_TRADING_TALK = re.compile(
    r"\b(?:trade|trading|forex|account|broker|invest\w*|deposit|demat|profit|app)\b", re.I)


def _aliases(name: str) -> set[str]:
    """The ways a registered name is likely to be written in a pitch."""
    parts = [name, re.sub(r"\([^)]*\)", " ", name)]
    pieces = _PROPRIETOR.split(name)
    if len(pieces) > 1:
        parts += pieces
    aliases = {normalize_name(_TITLE.sub("", part.strip(" ()[]:,.-"))) for part in parts}
    return {a for a in aliases if len(a) >= 4}


def _words_close(alias: str, window: str) -> bool:
    """A spelling slip keeps each word recognisable; a different phrase does not."""
    return all(fuzz.ratio(a, b) >= 85 for a, b in zip(alias.split(), window.split()))


def _name_hits(conn, text: str, ex: Extracted, lookup: bool):
    """Yield (entity row, via, score, weak) for every listed name written in the pitch."""
    prose = normalize_text(text)
    for link in [*ex.urls, *ex.emails]:  # links are judged by host, not read as names
        prose = re.sub(re.escape(link) + r"\S*", " ", prose, flags=re.I)
    pitch = normalize_name(prose)
    padded, words = f" {pitch} ", pitch.split()
    # "Olymptrade" for "Olymp Trade", "Octa FX" for "OctaFX".
    joined = {"".join(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)}
    windows: dict[int, list[str]] = {}
    regulator_talk = lookup or bool(_REGULATOR_TALK.search(prose))
    trading_talk = lookup or bool(_TRADING_TALK.search(prose))

    for row in conn.execute("select * from entities"):
        rbi = row["source_key"] == "rbi_alert"
        short = row["name_norm"]
        # "XM", "FBS": too short to read anywhere but in talk about trading.
        if rbi and 2 <= len(short) < 4 and trading_talk and f" {short} " in padded:
            yield row, "name_exact", 100.0, False
            continue
        best = None
        for alias in _aliases(row["name"]):
            parts = alias.split()
            size = len(parts)
            # "Rohit" is a registered adviser and also anyone's friend.
            if size == 1 and not rbi and not regulator_talk:
                continue
            ordinary = all(w in _ORDINARY for w in parts) or (size == 1 and not rbi)
            weak = ordinary and not lookup
            compact = alias.replace(" ", "")
            if f" {alias} " in padded or (rbi and len(compact) >= 5 and compact in joined):
                best = ("name_exact", 100.0, weak)
                if not weak:
                    break
                continue
            if size >= 2 and len(alias) >= 8:
                if size not in windows:
                    windows[size] = [" ".join(words[i:i + size])
                                     for i in range(len(words) - size + 1)]
                for window, score, _ in process.extract(
                        alias, windows[size], scorer=fuzz.ratio, score_cutoff=90, limit=None):
                    if _words_close(alias, window) and (not best or score > best[1]):
                        best = ("name_fuzzy", score, weak)
        if best:
            yield row, *best


def _label(host: str) -> str:
    """The owner's part of a host: "octafx" in "www.octafx.com" or "octafx.co.in"."""
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com"):
        return parts[-3]
    return parts[-2]


def _lookalike_hits(conn, ex: Extracted):
    """RBI entries whose name or listed address shares a link's label: "binomo.com"."""
    labels = {_label(host) for host in ex.domains}
    if not labels:
        return
    listed: dict[int, set[str]] = {}
    for row in conn.execute("select entity_id, value from identifiers where kind = 'domain'"):
        listed.setdefault(row["entity_id"], set()).add(_label(row["value"]))
    for row in conn.execute("select * from entities where source_key = 'rbi_alert'"):
        if labels & (listed.get(row["id"], set()) | {row["name_norm"].replace(" ", "")}):
            yield row


def _on_domain(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def match(conn: sqlite3.Connection, text: str, ex: Extracted,
          lookup: bool = False) -> MatchResult:
    """`lookup` means the caller named what to check, so no word is taken as chance."""
    result = MatchResult()
    hits: dict[int, EntityHit] = {}

    def add(row, via: str, score: float = 100.0, weak: bool = False) -> None:
        current = hits.get(row["id"])
        if current is None or _PRIORITY[via] < _PRIORITY[current.via]:
            hits[row["id"]] = EntityHit(
                source_key=row["source_key"], entity_id=row["id"], name=row["name"],
                reg_no=row["reg_no"], valid_until=row["valid_until"], via=via, score=score,
                weak=weak)

    loaded = {r["key"] for r in conn.execute("select key from sources")}
    for reg_no in ex.reg_nos:
        source = _REG_LISTS.get(reg_no[:3])
        if source not in loaded:
            result.reg_nos_not_checked.append(reg_no)
            continue
        rows = conn.execute(
            "select * from entities where source_key = ? and reg_no = ?", (source, reg_no)).fetchall()
        if not rows:
            result.reg_nos_not_found.append(reg_no)
        for row in rows:
            add(row, "reg_no")

    if ex.domains:
        listed = conn.execute(
            "select e.*, i.value from identifiers i join entities e on e.id = i.entity_id"
            " where i.kind = 'domain'")
        for row in listed:
            if any(_on_domain(host, row["value"]) for host in ex.domains):
                add(row, "domain")

    for row, via, score, weak in _name_hits(conn, text, ex, lookup):
        add(row, via, score, weak)
    for row in _lookalike_hits(conn, ex):
        add(row, "name_fuzzy")
    for phone in ex.phones:
        for row in conn.execute(
                "select e.* from identifiers i join entities e on e.id = i.entity_id"
                " where i.kind = 'phone' and instr(i.value, ?) > 0", (phone,)):
            add(row, "phone")

    result.hits = sorted(hits.values(), key=lambda h: (_PRIORITY[h.via], -h.score, h.entity_id))
    _compare_contacts(conn, ex, result)
    return result


def _compare_contacts(conn, ex: Extracted, result: MatchResult) -> None:
    """Compare with every matched SEBI entity; matching any one of them counts."""
    # A hit found only through the phone says nothing about who the pitch claims to be.
    named = [h for h in result.hits if h.source_key.startswith("sebi_") and h.via != "phone"]
    if not named:
        return
    ids = [h.entity_id for h in named]
    official: dict[str, list[str]] = {"phone": [], "domain": [], "email": []}
    marks = ",".join("?" * len(ids))
    for row in conn.execute(f"select kind, value from identifiers where entity_id in ({marks})", ids):
        official[row["kind"]].append(row["value"])

    def check(kind: str, value: str, matches) -> None:
        if not official[kind]:
            status = "no_record"
        else:
            status = "match" if any(matches(value, o) for o in official[kind]) else "mismatch"
        result.contacts.append(ContactCheck(kind=kind, value=value, status=status))

    for phone in ex.phones:
        # SEBI sometimes runs several numbers together, so look inside the string.
        check("phone", phone, lambda p, o: p in o)
    for host in ex.domains:
        check("domain", host, _on_domain)
    for upi in ex.upi_ids:
        status = "confirm_on_sebi_check" if upi.split("@")[1].startswith("valid") else "mismatch"
        result.contacts.append(ContactCheck(kind="upi", value=upi, status=status))
    result.impersonation = any(not h.weak for h in named) and any(
        c.status in ("mismatch", "no_record") for c in result.contacts)
    # E-mails and handles lower trust but do not by themselves mean impersonation.
    for email in ex.emails:
        check("email", email, str.__eq__)
    result.contacts += [ContactCheck(kind="handle", value=h, status="no_record") for h in ex.handles]
