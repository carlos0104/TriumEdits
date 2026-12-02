from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from trium.auth.passwords import DUMMY_HASH, verify_password
from trium.db.models import User, UserSession

SESSION_LIFETIME = timedelta(days=30)
_TOUCH_INTERVAL = timedelta(minutes=5)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        verify_password(password, DUMMY_HASH)  # same cost as a real check
        return None
    if not user.is_active or not verify_password(password, user.password_hash):
        return None
    return user


def create_session(db: Session, user: User, *, user_agent: str | None = None) -> str:
    """Create a session and return the raw token (only its hash is stored)."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=_hash_token(token),
            expires_at=now + SESSION_LIFETIME,
            last_seen_at=now,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    # Housekeeping: drop this user's expired sessions.
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now))
    db.commit()
    return token


def resolve_session(db: Session, token: str | None) -> User | None:
    if not token or len(token) > 256:
        return None
    now = datetime.now(UTC)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == _hash_token(token)))
    if session is None or session.expires_at <= now:
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    if session.last_seen_at is None or now - session.last_seen_at > _TOUCH_INTERVAL:
        session.last_seen_at = now
        db.commit()
    return user


def revoke_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == _hash_token(token)))
        db.commit()


def revoke_all(db: Session, user: User) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
