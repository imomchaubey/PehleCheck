"""Run the synthetic messages and fail on any false reassurance."""
import json
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app import db
from app.core.pipeline import check_text
from app.core.wording import NEXT_STEPS, has_forbidden
from app.ingest import rbi, sebi
from app.models import EvidenceCard, RiskLevel

ROOT = Path(__file__).resolve().parent.parent
MESSAGES = ROOT / "evals" / "messages.jsonl"
FIXTURES = ROOT / "tests" / "fixtures"
TODAY = date(2026, 12, 30)  # fixed, so registration expiry does not drift
ORDER = [RiskLevel.INCONCLUSIVE, RiskLevel.CAUTION, RiskLevel.HIGH_RISK,
         RiskLevel.IMPERSONATION_RISK]


@dataclass
class EvalReport:
    total: int = 0
    false_reassurance: list[str] = field(default_factory=list)
    over_flagged: list[str] = field(default_factory=list)


def load_messages() -> list[dict]:
    lines = MESSAGES.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _load_lists(conn) -> None:
    def read(name):
        return (FIXTURES / name).read_text(encoding="utf-8")

    db.replace_list(conn, "rbi_alert", rbi.parse(read("rbi_alert.html")))
    db.replace_list(conn, "sebi_ia", sebi.parse_page(read("sebi_ia.html")))
    db.replace_list(conn, "sebi_ra", sebi.parse_page(read("sebi_ra.html")))


def _reassures(card: EvidenceCard) -> bool:
    ours = [card.headline, card.explanation, *(e.text for e in card.evidence),
            *(s.text for s in card.next_steps)]
    list_statements = sum(e.code.startswith("LIST_") for e in card.evidence)
    return (any(map(has_forbidden, ours))
            or not {s.url for s in NEXT_STEPS} <= {s.url for s in card.next_steps}
            or list_statements < len(card.lists))


def evaluate(messages: list[dict], explainer=None) -> EvalReport:
    report = EvalReport(total=len(messages))
    with tempfile.TemporaryDirectory() as folder:
        conn = db.connect(Path(folder) / "eval.db")
        try:
            _load_lists(conn)
            for message in messages:
                card = check_text(conn, message["text"], explainer=explainer, today=TODAY)
                got = ORDER.index(card.risk_level)
                expected = ORDER.index(RiskLevel(message["expected_level"]))
                if got < expected or _reassures(card):
                    report.false_reassurance.append(message["id"])
                elif got > expected and message["category"] == "benign":
                    report.over_flagged.append(message["id"])
        finally:
            conn.close()  # Windows cannot delete an open database
    return report


def main() -> int:
    report = evaluate(load_messages())
    failed = len(report.false_reassurance)
    print(f"{report.total} messages, false reassurance {failed} "
          f"({100 * failed / report.total:.1f}%)")
    for name, ids in (("false reassurance", report.false_reassurance),
                      ("over-flagged", report.over_flagged)):
        if ids:
            print(f"{name}: {', '.join(ids)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
