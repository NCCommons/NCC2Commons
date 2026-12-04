"""Shared pytest fixtures (phase 2 task 6).

All wiki HTTP is mocked — tests never hit production wikis
(12-testing-strategy.md principle 3).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from main_app import create_app  # noqa: E402
from main_app.config.settings import TestConfig  # noqa: E402
from main_app.utils import cdn as cdn_module  # noqa: E402

GOLDEN_DIR = Path(__file__).resolve().parent / "parity" / "golden"


@pytest.fixture(autouse=True)
def _no_cdn_network(monkeypatch):
    """Never perform the CDN health check over the network in tests."""
    monkeypatch.setattr(
        "main_app.blueprints.main.routes.cdn_base",
        lambda *a, **k: "https://cdnjs.cloudflare.com",
    )
    monkeypatch.setattr(cdn_module, "_cache", {"host": "https://cdnjs.cloudflare.com", "checked_at": 0.0})


@pytest.fixture()
def app(tmp_path):
    TestConfig.JOBS_DIR = str(tmp_path / "jobs")
    TestConfig.TMP_DIR = str(tmp_path / "tmp")
    Path(TestConfig.TMP_DIR).mkdir(parents=True, exist_ok=True)
    application = create_app(TestConfig)
    application.config["WTF_CSRF_ENABLED"] = False
    yield application
    TestConfig.JOBS_DIR = ""
    TestConfig.TMP_DIR = ""


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def logged_in_client(app):
    """Client with a verified session (as if OAuth callback succeeded)."""
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["access_key"] = "access-key-123"
        sess["access_secret"] = "access-secret-456"
        sess["username"] = "TestUser"
    yield client


@pytest.fixture()
def anon_client(app):
    return app.test_client()
