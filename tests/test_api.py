from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import create_app
from tests.conftest import load_fixtures


def client_for(path) -> TestClient:
    return TestClient(create_app(db_path=path))


@pytest.fixture
def client(tmp_path):
    conn = db.connect(tmp_path / "api.db")
    load_fixtures(conn)
    conn.close()
    return client_for(tmp_path / "api.db")


def test_check_returns_a_card(client):
    response = client.post("/check", json={"text": "https://zorvexfx.example"})
    assert response.status_code == 200
    card = response.json()
    assert card["risk_level"] == "HIGH_RISK" and len(card["next_steps"]) == 4


@pytest.mark.parametrize("body", [
    {"text": ""}, {"text": "  \n "}, {"text": "secretpitch" * 455}, {"text": ["secretpitch"]},
    {"txt": "secretpitch"},
])
def test_bad_text_is_rejected_without_being_echoed(client, body):
    response = client.post("/check", json=body)
    assert response.status_code == 422 and "secretpitch" not in response.text


def test_broken_json_is_rejected_without_being_echoed(client):
    response = client.post("/check", content='{"text": "secretpitch',
                           headers={"content-type": "application/json"})
    assert response.status_code == 422 and "secretpitch" not in response.text


def test_health(client, tmp_path):
    assert client.get("/health").json()["status"] == "ok"
    empty = client_for(tmp_path / "empty.db").get("/health").json()
    assert empty["status"] == "degraded" and len(empty["lists"]) == 3


def test_page(client):
    response = client.get("/")
    assert response.status_code == 200 and "Check karo" in response.text
    page = Path("app/static/index.html").read_text(encoding="utf-8")
    assert "innerHTML" not in page
