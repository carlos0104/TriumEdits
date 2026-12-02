"""Login attempt limiter backed by Redis (shared by every API process)."""

from __future__ import annotations

import hashlib

import redis

from trium.settings import get_settings

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


def _client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=2)


def _key(email: str, ip: str) -> str:
    digest = hashlib.sha256(f"{email.strip().lower()}|{ip}".encode()).hexdigest()
    return f"trium:login-failures:{digest}"


def is_blocked(email: str, ip: str) -> bool:
    try:
        value = _client().get(_key(email, ip))
    except redis.RedisError:
        return False  # fail open: Redis down must not lock everyone out
    return value is not None and int(value) >= MAX_FAILURES


def record_failure(email: str, ip: str) -> None:
    try:
        client = _client()
        key = _key(email, ip)
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, WINDOW_SECONDS, nx=True)
        pipe.execute()
    except redis.RedisError:
        pass


def reset(email: str, ip: str) -> None:
    try:
        _client().delete(_key(email, ip))
    except redis.RedisError:
        pass
