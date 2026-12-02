from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from trium.auth.sessions import resolve_session
from trium.db.models import User
from trium.db.session import get_sessionmaker

SESSION_COOKIE = "trium_session"
CSRF_HEADER = "x-trium-csrf"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_db() -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


Db = Annotated[Session, Depends(get_db)]


def require_csrf_header(request: Request) -> None:
    """State-changing requests must carry a custom header.

    Browsers cannot add custom headers to cross-site requests without a CORS
    preflight (which our API does not allow), so this blocks CSRF while the
    session cookie is SameSite=Lax.
    """
    if request.method not in _SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cabeçalho de segurança ausente.")


def current_user(request: Request, db: Db) -> User:
    user = resolve_session(db, request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    require_csrf_header(request)
    return user


CurrentUser = Annotated[User, Depends(current_user)]
