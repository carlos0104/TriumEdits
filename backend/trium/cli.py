"""Account administration (personal use: no public sign-up).

    uv run python -m trium.cli create-user --email voce@exemplo.com --name "Seu nome" [--admin]
    uv run python -m trium.cli set-password --email voce@exemplo.com
    uv run python -m trium.cli deactivate --email voce@exemplo.com

The password is read from the terminal without echo, or from stdin with --password-stdin.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import func, select

from trium.auth.passwords import WeakPassword, hash_password
from trium.auth.sessions import revoke_all
from trium.db.models import User, UserRole
from trium.db.session import session_scope


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Senha: ")
    if first != getpass.getpass("Repita a senha: "):
        raise SystemExit("As senhas não conferem.")
    return first


def _find(db, email: str) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        raise SystemExit(f"Usuário não encontrado: {email}")
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m trium.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-user")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--admin", action="store_true")
    create.add_argument("--password-stdin", action="store_true")

    setpw = sub.add_parser("set-password")
    setpw.add_argument("--email", required=True)
    setpw.add_argument("--password-stdin", action="store_true")

    sub.add_parser(
        "ensure-admin",
        help="Create or update the admin from TRIUM_ADMIN_EMAIL / TRIUM_ADMIN_PASSWORD (for one-container hosting).",
    )

    deactivate = sub.add_parser("deactivate")
    deactivate.add_argument("--email", required=True)

    args = parser.parse_args(argv)
    try:
        with session_scope() as db:
            if args.command == "create-user":
                exists = db.scalar(select(User.id).where(func.lower(User.email) == args.email.strip().lower()))
                if exists:
                    raise SystemExit(f"Já existe um usuário com o e-mail {args.email}")
                user = User(
                    email=args.email.strip(),
                    display_name=args.name.strip(),
                    role=UserRole.ADMIN if args.admin else UserRole.MEMBER,
                    password_hash=hash_password(_read_password(args.password_stdin)),
                )
                db.add(user)
                print(f"Usuário criado: {user.email}")
            elif args.command == "set-password":
                user = _find(db, args.email)
                user.password_hash = hash_password(_read_password(args.password_stdin))
                db.flush()
                revoke_all(db, user)
                print("Senha alterada; sessões abertas foram encerradas.")
            elif args.command == "ensure-admin":
                email = os.environ.get("TRIUM_ADMIN_EMAIL", "").strip()
                password = os.environ.get("TRIUM_ADMIN_PASSWORD", "")
                if not email or not password:
                    print("TRIUM_ADMIN_EMAIL/TRIUM_ADMIN_PASSWORD não definidos; nenhuma conta criada.")
                    return 0
                user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
                if user is None:
                    name = os.environ.get("TRIUM_ADMIN_NAME", "").strip() or email.split("@")[0]
                    db.add(User(email=email, display_name=name, role=UserRole.ADMIN, password_hash=hash_password(password)))
                    print(f"Conta criada: {email}")
                else:
                    user.password_hash = hash_password(password)
                    user.is_active = True
                    print(f"Conta atualizada: {email}")
            elif args.command == "deactivate":
                user = _find(db, args.email)
                user.is_active = False
                db.flush()
                revoke_all(db, user)
                print("Usuário desativado.")
    except WeakPassword as exc:
        raise SystemExit(str(exc)) from exc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
