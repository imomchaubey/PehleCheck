from pathlib import Path

import pytest

from app import db
from app.ingest import rbi, sebi


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(tmp_path / "test.db")
    yield connection
    connection.close()


FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def load_fixtures(connection):
    db.replace_list(connection, "rbi_alert", rbi.parse(read("rbi_alert.html")))
    db.replace_list(connection, "sebi_ia", sebi.parse_page(read("sebi_ia.html")))
    db.replace_list(connection, "sebi_ra", sebi.parse_page(read("sebi_ra.html")))


@pytest.fixture
def loaded_conn(conn):
    load_fixtures(conn)
    return conn
