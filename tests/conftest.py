"""Shared pytest setup: stub the user directory and relax rate limits."""

import os

# Use effectively unlimited rate limits for the test suite; dedicated tests
# tighten them per-test via monkeypatch.setenv.
os.environ.setdefault("RATE_LIMIT_LOGIN", "10000/minute")
os.environ.setdefault("RATE_LIMIT_ASK", "10000/minute")

import pytest

from src import auth


@pytest.fixture(autouse=True, scope="session")
def _test_user_directory():
    """Replace the Postgres-backed user lookup with in-memory test users."""
    users = {
        "alice": auth.UserInDB(
            username="alice",
            role="student",
            hashed_password=auth.hash_password("studentpass"),
        ),
        "bob": auth.UserInDB(
            username="bob",
            role="professor",
            hashed_password=auth.hash_password("profpass"),
        ),
        "carol": auth.UserInDB(
            username="carol",
            role="admin",
            hashed_password=auth.hash_password("adminpass"),
        ),
    }
    original = auth.get_user
    auth.get_user = users.get
    yield
    auth.get_user = original
