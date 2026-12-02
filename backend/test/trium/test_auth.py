import pytest

from test.trium.conftest import PASSWORD, login, make_user, requires_db

pytestmark = requires_db


def test_password_hash_round_trip():
    from trium.auth.passwords import WeakPassword, hash_password, verify_password

    encoded = hash_password("uma senha longa")
    assert encoded.startswith("scrypt$") and "uma senha longa" not in encoded
    assert verify_password("uma senha longa", encoded)
    assert not verify_password("outra senha longa", encoded)
    assert not verify_password("x", None)
    with pytest.raises(WeakPassword):
        hash_password("curta")


def test_login_sets_httponly_cookie_and_me_works(db, api):
    make_user(db, "Equipe@TriumEdits.dev")
    response = login(api, "equipe@triumedits.dev")  # e-mail is case-insensitive
    cookie = response.headers["set-cookie"]
    assert "trium_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert response.json()["email"] == "Equipe@TriumEdits.dev"
    assert "password" not in response.text
    assert api.get("/api/v2/auth/me").json()["email"] == "Equipe@TriumEdits.dev"


def test_only_token_hash_is_stored(db, api):
    from trium.db.models import UserSession

    make_user(db, "a@triumedits.dev")
    login(api, "a@triumedits.dev")
    token = api.cookies.get("trium_session")
    stored = db.query(UserSession).one()
    assert stored.token_hash != token and len(stored.token_hash) == 64


def test_wrong_password_and_unknown_user_look_the_same(db, api):
    make_user(db, "a@triumedits.dev")
    wrong = api.post("/api/v2/auth/login", json={"email": "a@triumedits.dev", "password": "errada-errada"})
    unknown = api.post("/api/v2/auth/login", json={"email": "z@triumedits.dev", "password": "errada-errada"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_requires_csrf_header(db, api):
    make_user(db, "a@triumedits.dev")
    response = api.post(
        "/api/v2/auth/login",
        json={"email": "a@triumedits.dev", "password": PASSWORD},
        headers={"x-trium-csrf": ""},
    )
    assert response.status_code == 403


def test_authenticated_writes_require_csrf_header(member, api):
    response = api.post("/api/v2/projects", json={"title": "x"}, headers={"x-trium-csrf": ""})
    assert response.status_code == 403
    assert api.get("/api/v2/projects", headers={"x-trium-csrf": ""}).status_code == 200


def test_logout_revokes_session(member, api):
    token = api.cookies.get("trium_session")
    assert api.post("/api/v2/auth/logout").status_code == 204
    api.cookies.set("trium_session", token)  # replaying the old cookie must fail
    assert api.get("/api/v2/auth/me").status_code == 401


def test_inactive_user_cannot_log_in_or_keep_session(db, api, member):
    member.is_active = False
    db.commit()
    assert api.get("/api/v2/auth/me").status_code == 401
    response = api.post("/api/v2/auth/login", json={"email": member.email, "password": PASSWORD})
    assert response.status_code == 401


def test_rate_limit_blocks_after_five_failures(db, api):
    import os

    os.environ.get("TRIUM_TEST_REDIS_URL") or pytest.skip("TRIUM_TEST_REDIS_URL not set")
    make_user(db, "a@triumedits.dev")
    for _ in range(5):
        api.post("/api/v2/auth/login", json={"email": "a@triumedits.dev", "password": "errada-errada"})
    blocked = api.post("/api/v2/auth/login", json={"email": "a@triumedits.dev", "password": PASSWORD})
    assert blocked.status_code == 429


def test_protected_routes_need_login(api):
    for path in ("/api/v2/media", "/api/v2/projects", "/api/v2/jobs", "/api/v2/dashboard", "/api/v2/auth/me"):
        assert api.get(path).status_code == 401, path


def test_cli_creates_user_and_rejects_weak_password(db, monkeypatch, capsys):
    import io

    from trium import cli
    from trium.db.models import User

    monkeypatch.setattr("sys.stdin", io.StringIO("senha-muito-boa\n"))
    assert cli.main(["create-user", "--email", "Novo@TriumEdits.dev", "--name", "Novo", "--password-stdin"]) == 0
    db.expire_all()
    user = db.query(User).filter_by(email="Novo@TriumEdits.dev").one()
    assert user.password_hash.startswith("scrypt$")
    monkeypatch.setattr("sys.stdin", io.StringIO("curta\n"))
    with pytest.raises(SystemExit):
        cli.main(["set-password", "--email", "novo@triumedits.dev", "--password-stdin"])


def test_samesite_none_for_framed_hosting(db, api, monkeypatch):
    from trium.settings import get_settings

    monkeypatch.setenv("TRIUM_COOKIE_SAMESITE", "none")
    get_settings.cache_clear()
    make_user(db, "space@triumedits.dev")
    cookie = login(api, "space@triumedits.dev").headers["set-cookie"]
    assert "SameSite=none" in cookie and "Secure" in cookie  # browsers require Secure with None


def test_ensure_admin_creates_then_updates(db, monkeypatch, capsys):
    from trium.auth.passwords import verify_password
    from trium.cli import main
    from trium.db.models import User, UserRole

    monkeypatch.delenv("TRIUM_ADMIN_EMAIL", raising=False)
    assert main(["ensure-admin"]) == 0 and "nenhuma conta" in capsys.readouterr().out
    monkeypatch.setenv("TRIUM_ADMIN_EMAIL", "Carlos@Exemplo.com")
    monkeypatch.setenv("TRIUM_ADMIN_PASSWORD", PASSWORD)
    assert main(["ensure-admin"]) == 0
    monkeypatch.setenv("TRIUM_ADMIN_PASSWORD", "outra senha bem longa")
    assert main(["ensure-admin"]) == 0
    db.expire_all()
    users = db.query(User).all()
    assert len(users) == 1 and users[0].role == UserRole.ADMIN
    assert verify_password("outra senha bem longa", users[0].password_hash)
