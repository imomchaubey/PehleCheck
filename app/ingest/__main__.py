"""Download and load the official lists: python -m app.ingest [source|all]."""
import argparse
import sys

from app import config, db
from app.ingest import fetch, rbi, sebi


def _parsed(key: str):
    if key == "rbi_alert":
        return rbi.parse(fetch.fetch_rbi())
    return sebi.parse_pages(fetch.fetch_sebi(config.SEBI_INTM_IDS[key]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingest", description=__doc__)
    parser.add_argument("source", nargs="?", default="all", choices=[*config.SOURCES, "all"])
    source = parser.parse_args(argv).source
    conn = db.connect(config.db_path())
    failed = False
    for key in config.SOURCES if source == "all" else [source]:
        try:
            parsed = _parsed(key)
            count = db.replace_list(conn, key, parsed)
            print(f"{key}: {count} rows as of {parsed.list_date.isoformat()}")
        except Exception as error:  # one bad source must not stop the others
            failed = True
            print(f"{key}: FAILED ({type(error).__name__}: {error})")
    conn.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
