"""Tests for API rate limiting on the auth and query endpoints."""

from fastapi.testclient import TestClient

from src.chain import CampusAnswer, Citation
from src import main
from src.main import app, limiter

client = TestClient(app)


def _token(username="alice", password="studentpass"):
    return client.post(
        "/token", data={"username": username, "password": password}
    ).json()["access_token"]


def test_login_rate_limit_returns_429(monkeypatch):
    """Repeated logins beyond RATE_LIMIT_LOGIN are rejected with 429."""
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "3/minute")
    limiter.reset()

    for _ in range(3):
        response = client.post(
            "/token", data={"username": "alice", "password": "studentpass"}
        )
        assert response.status_code == 200

    response = client.post(
        "/token", data={"username": "alice", "password": "studentpass"}
    )
    assert response.status_code == 429


def test_ask_rate_limit_returns_429(monkeypatch):
    """Repeated queries beyond RATE_LIMIT_ASK are rejected with 429."""
    monkeypatch.setenv("RATE_LIMIT_ASK", "3/minute")
    limiter.reset()

    token = _token()
    headers = {"Authorization": f"Bearer {token}"}

    def fake_ask(question, role, config=None):
        return CampusAnswer(
            found=True,
            answer="ok",
            citations=[Citation(document="Student Handbook", page=1)],
        ), []

    monkeypatch.setattr(main, "ask", fake_ask)

    for _ in range(3):
        response = client.post(
            "/ask",
            headers=headers,
            json={"question": "What is the attendance policy?"},
        )
        assert response.status_code == 200

    response = client.post(
        "/ask",
        headers=headers,
        json={"question": "What is the attendance policy?"},
    )
    assert response.status_code == 429


def test_health_endpoint_reports_database(monkeypatch):
    """GET /health returns service status and a database probe result."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] in {"ok", "unavailable"}
