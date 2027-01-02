"""Each visitor has their own rate limit. Counts are kept in memory and the
database is faked, so these tests need neither Redis nor Postgres."""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.main import app

LOGIN_LIMIT = 10   # per minute, set in app/api/auth.py


@pytest.fixture
def log_in(monkeypatch):
    """Try to log in with a wrong password; returns the status code."""
    monkeypatch.setattr(limiter, "enabled", True)
    monkeypatch.setattr(limiter, "_limiter", FixedWindowRateLimiter(MemoryStorage()))
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    client = TestClient(app)   # like production, every request comes from one address

    def send(**headers):
        headers = {name.replace("_", "-"): value for name, value in headers.items()}
        return client.post("/auth/login", data={"username": "a@example.com", "password": "wrong"}, headers=headers).status_code

    return send


def test_one_visitor_at_the_limit_does_not_block_another(log_in):
    first = [log_in(X_Real_IP="203.0.113.1") for _ in range(LOGIN_LIMIT + 1)]
    assert first == [401] * LOGIN_LIMIT + [429]
    assert log_in(X_Real_IP="203.0.113.2") == 401


def test_a_made_up_forwarded_address_does_not_reset_the_limit(log_in):
    # nginx replaces X-Real-IP, but it keeps what a visitor put in X-Forwarded-For.
    tries = [log_in(X_Real_IP="203.0.113.1", X_Forwarded_For=f"198.51.100.{i}") for i in range(LOGIN_LIMIT + 1)]
    assert tries[-1] == 429


def test_without_a_proxy_the_connection_address_is_used(log_in):
    assert [log_in() for _ in range(LOGIN_LIMIT + 1)] == [401] * LOGIN_LIMIT + [429]
