from __future__ import annotations

import argparse
import getpass
import sys

from app.auth.passwords import hash_password
from app.auth.permissions import USER_ROLES
from app.auth.repository import create_auth_repository
from app.core.config import get_settings


def _password_from_prompt() -> str:
    password = getpass.getpass("Password (minimum 12 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match")
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision Luanda GeoData Hub users")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_parser = subparsers.add_parser("create-user")
    create_parser.add_argument("--username", required=True)
    create_parser.add_argument("--name", required=True)
    create_parser.add_argument("--email", required=True)
    create_parser.add_argument("--role", choices=sorted(USER_ROLES), default="viewer")
    disable_parser = subparsers.add_parser("disable-user")
    disable_parser.add_argument("--username", required=True)
    enable_parser = subparsers.add_parser("enable-user")
    enable_parser.add_argument("--username", required=True)
    reset_parser = subparsers.add_parser("reset-password")
    reset_parser.add_argument("--username", required=True)
    role_parser = subparsers.add_parser("set-role")
    role_parser.add_argument("--username", required=True)
    role_parser.add_argument("--role", choices=sorted(USER_ROLES), required=True)
    profile_parser = subparsers.add_parser("set-profile")
    profile_parser.add_argument("--username", required=True)
    profile_parser.add_argument("--name", required=True)
    profile_parser.add_argument("--email", required=True)
    subparsers.add_parser("list-users")
    subparsers.add_parser("audit-log")

    args = parser.parse_args()

    repository = create_auth_repository(get_settings())
    actor = getpass.getuser()
    try:
        if args.command == "create-user":
            user = repository.create_user(
                args.username,
                hash_password(_password_from_prompt()),
                role=args.role,
                name=args.name,
                email=args.email,
                actor=actor,
            )
            print(f"Created user: {user['username']} ({user['role']})")
        elif args.command == "disable-user":
            if not repository.set_user_active(args.username, False, actor=actor):
                raise ValueError(f"User not found: {args.username}")
            print(f"Disabled user: {repository.normalize_username(args.username)}")
        elif args.command == "enable-user":
            if not repository.set_user_active(args.username, True, actor=actor):
                raise ValueError(f"User not found: {args.username}")
            print(f"Enabled user: {repository.normalize_username(args.username)}")
        elif args.command == "reset-password":
            password_hash = hash_password(_password_from_prompt())
            if not repository.update_password(args.username, password_hash, actor=actor):
                raise ValueError(f"User not found: {args.username}")
            print(f"Reset password: {repository.normalize_username(args.username)}")
        elif args.command == "set-role":
            if not repository.set_user_role(args.username, args.role, actor=actor):
                raise ValueError(f"User not found: {args.username}")
            print(
                f"Set role for {repository.normalize_username(args.username)}: "
                f"{args.role}"
            )
        elif args.command == "set-profile":
            if not repository.update_user_profile(
                args.username,
                name=args.name,
                email=args.email,
                actor=actor,
            ):
                raise ValueError(f"User not found: {args.username}")
            print(f"Updated profile: {repository.normalize_username(args.username)}")
        elif args.command == "audit-log":
            for entry in repository.list_audit_events():
                print(
                    f"{entry['created_at']}\t{entry['actor']}\t"
                    f"{entry['action']}\t{entry['target_user_id']}\t{entry['details']}"
                )
        else:
            for user in repository.list_users():
                state = "active" if user["is_active"] else "disabled"
                print(
                    f"{user['username']}\t{user['role']}\t{state}\t{user['created_at']}"
                )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
    finally:
        repository.close()


if __name__ == "__main__":
    main()
