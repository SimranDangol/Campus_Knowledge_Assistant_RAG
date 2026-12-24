"""Tests for admin user-management endpoints (RBAC + CRUD)."""

import pytest
from fastapi.testclient import TestClient

from src import main
from src.main import app

client = TestClient(app)


def _token(username, password):
    resp = client.post("/token", data={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.fixture
def admin_token():
    return _token("carol", "adminpass")


@pytest.fixture
def student_token():
    return _token("alice", "studentpass")


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_admin_users_requires_auth():
    assert client.get("/admin/users").status_code == 401


def test_admin_users_forbidden_for_student(student_token):
    assert client.get("/admin/users", headers=_auth(student_token)).status_code == 403
    assert (
        client.post(
            "/admin/users",
            headers=_auth(student_token),
            json={"username": "xuser1", "password": "password123", "role": "student"},
        ).status_code
        == 403
    )


def test_admin_list_users(admin_token, monkeypatch):
    monkeypatch.setattr(
        main,
        "list_users",
        lambda: [
            {"username": "alice", "role": "student", "disabled": False,
             "created_at": "2026-01-01T00:00:00"}
        ],
    )
    resp = client.get("/admin/users", headers=_auth(admin_token))
    assert resp.status_code == 200
    assert resp.json()["users"][0]["username"] == "alice"


def test_admin_create_user(admin_token, monkeypatch):
    calls = []
    monkeypatch.setattr(
        main, "create_user",
        lambda u, p, r: calls.append((u, p, r)),
    )
    resp = client.post(
        "/admin/users",
        headers=_auth(admin_token),
        json={"username": "dave", "password": "password123", "role": "professor"},
    )
    assert resp.status_code == 201
    assert calls == [("dave", "password123", "professor")]


def test_admin_create_user_duplicate_conflict(admin_token, monkeypatch):
    def raise_dup(u, p, r):
        raise ValueError("User 'dave' already exists")

    monkeypatch.setattr(main, "create_user", raise_dup)
    resp = client.post(
        "/admin/users",
        headers=_auth(admin_token),
        json={"username": "dave", "password": "password123", "role": "student"},
    )
    assert resp.status_code == 409


def test_admin_create_user_rejects_bad_role(admin_token):
    resp = client.post(
        "/admin/users",
        headers=_auth(admin_token),
        json={"username": "dave", "password": "password123", "role": "superuser"},
    )
    assert resp.status_code == 422


def test_admin_update_user_role(admin_token, monkeypatch):
    calls = []
    monkeypatch.setattr(
        main, "update_user",
        lambda username, **kw: calls.append((username, kw)) or True,
    )
    resp = client.patch(
        "/admin/users/alice",
        headers=_auth(admin_token),
        json={"role": "professor"},
    )
    assert resp.status_code == 200
    assert calls == [("alice", {"role": "professor"})]


def test_admin_cannot_disable_self(admin_token):
    resp = client.patch(
        "/admin/users/carol",
        headers=_auth(admin_token),
        json={"disabled": True},
    )
    assert resp.status_code == 400


def test_admin_update_missing_user(admin_token, monkeypatch):
    monkeypatch.setattr(main, "update_user", lambda username, **kw: False)
    resp = client.patch(
        "/admin/users/ghost",
        headers=_auth(admin_token),
        json={"role": "student"},
    )
    assert resp.status_code == 404
