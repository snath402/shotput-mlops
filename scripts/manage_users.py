from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

from shotput_mlops.auth import AuthStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Shotput MLOps users")
    parser.add_argument(
        "command",
        choices=["create-admin", "create-user", "disable"],
    )
    parser.add_argument("username", nargs="?")
    parser.add_argument("--password")
    parser.add_argument("--role", choices=["admin", "coach", "athlete"])
    parser.add_argument("--athlete-id")
    parser.add_argument("--display-name")
    args = parser.parse_args()

    root = Path(
        os.environ.get("SHOTPUT_PROJECT_ROOT", Path(__file__).resolve().parents[1])
    )
    store = AuthStore(root / "data" / "auth" / "users.sqlite3")

    if args.command == "disable":
        if not args.username:
            parser.error("disable requires username")
        with sqlite3.connect(store.db_path) as connection:
            cursor = connection.execute(
                "UPDATE users SET enabled = 0 WHERE username = ?",
                (args.username.strip().lower(),),
            )
        print(f"{cursor.rowcount} user disabled")
        return

    if not args.username or not args.password:
        parser.error("create commands require username and --password")
    role = "admin" if args.command == "create-admin" else args.role
    if role is None:
        parser.error("create-user requires --role")
    user = store.create_user(
        args.username,
        args.password,
        role,
        args.athlete_id,
        args.display_name,
    )
    print(
        f"Created {user.role} user '{user.username}'"
        + (f" for {user.athlete_id}" if user.athlete_id else "")
    )


if __name__ == "__main__":
    main()
