"""
seed_users.py - Manage application users in the PostgreSQL `app_users` table.

Usage:
    uv run python -m src.seed_users init
    uv run python -m src.seed_users create --username alice --role student
    uv run python -m src.seed_users list

Passwords are prompted interactively (never passed on the command line) and
stored as bcrypt hashes. `create` upserts: re-running it resets the password
and role for an existing username.
"""

import argparse
import getpass
import sys

import psycopg

from src.auth import PSYCOPG_CONN, VALID_ROLES, ensure_users_table, hash_password


def cmd_init(_args):
    ensure_users_table()
    print("[OK] app_users table is ready.")


def cmd_create(args):
    ensure_users_table()

    password = getpass.getpass("Password: ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        sys.exit("Error: passwords do not match")
    if len(password) < 8:
        sys.exit("Error: password must be at least 8 characters")

    hashed = hash_password(password)
    with psycopg.connect(PSYCOPG_CONN) as conn:
        conn.execute(
            """
            INSERT INTO app_users (username, role, hashed_password)
            VALUES (%s, %s, %s)
            ON CONFLICT (username) DO UPDATE
            SET role = EXCLUDED.role,
                hashed_password = EXCLUDED.hashed_password,
                disabled = FALSE
            """,
            (args.username, args.role, hashed),
        )
        conn.commit()
    print(f"[OK] User '{args.username}' ({args.role}) saved.")


def cmd_list(_args):
    ensure_users_table()
    with psycopg.connect(PSYCOPG_CONN) as conn:
        rows = conn.execute(
            "SELECT username, role, disabled, created_at "
            "FROM app_users ORDER BY username"
        ).fetchall()
    if not rows:
        print("No users found. Create one with `src.seed_users create`.")
        return
    print(f"{'USERNAME':<20} {'ROLE':<12} {'DISABLED':<10} CREATED_AT")
    for username, role, disabled, created_at in rows:
        print(f"{username:<20} {role:<12} {str(disabled):<10} {created_at}")


def main():
    parser = argparse.ArgumentParser(
        description="Manage Campus Assistant users in the app_users table."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create the app_users table if missing")

    create = sub.add_parser("create", help="Create or reset a user")
    create.add_argument("--username", required=True)
    create.add_argument("--role", required=True, choices=VALID_ROLES)

    sub.add_parser("list", help="List registered users")

    args = parser.parse_args()
    {"init": cmd_init, "create": cmd_create, "list": cmd_list}[args.command](args)


if __name__ == "__main__":
    main()
