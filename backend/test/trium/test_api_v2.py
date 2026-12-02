import os

import pytest
from fastapi.testclient import TestClient

from test.trium.conftest import requires_db


@pytest.fixture
def client():
    from app.asgi import app

    return TestClient(app)


@requires_db
def test_health_reports_every_component(db, client):
    os.environ.get("TRIUM_TEST_REDIS_URL") or pytest.skip("TRIUM_TEST_REDIS_URL not set")
    body = client.get("/api/v2/health").json()
    assert set(body["components"]) == {"database", "redis", "storage", "ffmpeg"}
    assert body["components"]["database"] == {"ok": True, "detail": "migração 0002"}
    assert body["components"]["redis"]["ok"]
    assert body["ok"] is True


def test_health_reports_database_down_without_crashing(platform_env, client, monkeypatch):
    from trium.db.session import reset_engine_cache

    monkeypatch.setenv("TRIUM_DATABASE_URL", "postgresql+psycopg://nobody@127.0.0.1:1/none")
    from trium.settings import get_settings

    get_settings.cache_clear()
    reset_engine_cache()
    body = client.get("/api/v2/health").json()
    assert body["ok"] is False
    assert body["components"]["database"]["ok"] is False
    assert "nobody" not in str(body)


def test_providers_never_expose_keys(client, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk-super-secret-value")
    response = client.get("/api/v2/providers")
    assert response.status_code == 200
    assert "sk-super-secret-value" not in response.text
    eleven = next(p for p in response.json() if p["name"] == "elevenlabs")
    assert eleven["configured"] is True
    assert "comercial" in eleven["usage_terms"]
