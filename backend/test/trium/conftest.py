"""Fixtures for platform tests.

Database tests run against a real PostgreSQL given by TRIUM_TEST_DATABASE_URL
(the schema is dropped and recreated). Without it they are skipped, and CI
always provides one.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND_ROOT = Path(__file__).resolve().parents[2]
TEST_DB_URL = os.environ.get("TRIUM_TEST_DATABASE_URL", "")

requires_db = pytest.mark.skipif(not TEST_DB_URL, reason="TRIUM_TEST_DATABASE_URL not set")
requires_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="ffmpeg not installed"
)


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


def reset_schema(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


@pytest.fixture
def platform_env(tmp_path, monkeypatch):
    """Point settings, engine and Celery at the test database and a temp store."""
    from trium.db.session import reset_engine_cache
    from trium.settings import get_settings

    monkeypatch.setenv("TRIUM_DATABASE_URL", TEST_DB_URL or "postgresql+psycopg://invalid/invalid")
    monkeypatch.setenv("TRIUM_STORAGE_ROOT", str(tmp_path / "store"))
    monkeypatch.setenv("TRIUM_REDIS_URL", os.environ.get("TRIUM_TEST_REDIS_URL", "redis://localhost:6379/15"))
    get_settings.cache_clear()
    reset_engine_cache()

    from trium.jobs.celery_app import celery_app

    previous = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = True
    yield get_settings()
    celery_app.conf.task_always_eager = previous
    reset_engine_cache()
    get_settings.cache_clear()


@pytest.fixture
def db(platform_env):
    """Fresh schema built by the real migrations, and a session on it."""
    if not TEST_DB_URL:
        pytest.skip("TRIUM_TEST_DATABASE_URL not set")
    reset_schema(TEST_DB_URL)
    command.upgrade(alembic_config(TEST_DB_URL), "head")
    from trium.db.session import get_sessionmaker

    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def user(db):
    from trium.db.models import User

    u = User(email="Equipe@TriumEdits.dev", display_name="Equipe")
    db.add(u)
    db.commit()
    return u


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, timeout=60)


@pytest.fixture
def sample_video(tmp_path) -> Path:
    path = tmp_path / "clip.mp4"
    _ffmpeg(
        "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    )
    return path


@pytest.fixture
def sample_image(tmp_path) -> Path:
    path = tmp_path / "logo.png"
    _ffmpeg("-f", "lavfi", "-i", "color=c=purple:size=64x32", "-frames:v", "1", str(path))
    return path


@pytest.fixture
def sample_audio(tmp_path) -> Path:
    path = tmp_path / "voz.wav"
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=2", str(path))
    return path


PASSWORD = "senha-forte-de-teste"


@pytest.fixture
def clear_login_limits(platform_env):
    import redis

    try:
        client = redis.Redis.from_url(platform_env.redis_url, socket_timeout=2)
        for key in client.scan_iter("trium:login-failures:*"):
            client.delete(key)
    except redis.RedisError:
        pass


@pytest.fixture
def api(db, clear_login_limits):
    """API client that sends the CSRF header like the web app does."""
    from fastapi.testclient import TestClient

    from app.asgi import app

    return TestClient(app, headers={"x-trium-csrf": "1"})


def make_user(db, email: str, password: str = PASSWORD):
    from trium.auth.passwords import hash_password
    from trium.db.models import User

    u = User(email=email, display_name=email.split("@")[0], password_hash=hash_password(password))
    db.add(u)
    db.commit()
    return u


def login(client, email: str, password: str = PASSWORD):
    response = client.post("/api/v2/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response


@pytest.fixture
def member(db, api):
    """A user with a password, logged in on ``api``."""
    u = make_user(db, "carlos@triumedits.dev")
    login(api, "carlos@triumedits.dev")
    return u
