from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class User:
    id: int
    username: str
    role: str
    athlete_id: str | None
    display_name: str


class AuthStore:
    def __init__(self, db_path: Path, session_secret: str | None = None) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.session_secret = (
            session_secret or os.environ.get("SHOTPUT_SESSION_SECRET")
            or secrets.token_hex(32)
        ).encode("utf-8")
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'coach', 'athlete')),
                    athlete_id TEXT,
                    display_name TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_digest TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                );
                """
            )

    @staticmethod
    def hash_password(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return "scrypt$16384$8$1$" + base64.urlsafe_b64encode(salt).decode(
            "ascii"
        ).rstrip("=") + "$" + base64.urlsafe_b64encode(digest).decode(
            "ascii"
        ).rstrip("=")

    @staticmethod
    def verify_password(password: str, encoded: str) -> bool:
        try:
            scheme, n, r, p, salt_text, digest_text = encoded.split("$")
            if scheme != "scrypt":
                return False
            salt = base64.urlsafe_b64decode(salt_text + "===")
            expected = base64.urlsafe_b64decode(digest_text + "===")
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=int(n),
                r=int(r),
                p=int(p),
            )
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    def create_user(
        self,
        username: str,
        password: str,
        role: str,
        athlete_id: str | None = None,
        display_name: str | None = None,
    ) -> User:
        if role not in {"admin", "coach", "athlete"}:
            raise ValueError("Invalid role")
        if role == "athlete" and not athlete_id:
            raise ValueError("Athlete users require athlete_id")
        if role != "athlete":
            athlete_id = None
        name = display_name or username
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                """
                INSERT INTO users(username, password_hash, role, athlete_id, display_name)
                VALUES (?, ?, ?, ?, ?)
                """,
                (username.strip().lower(), self.hash_password(password), role,
                 athlete_id, name),
            )
            user_id = int(cursor.lastrowid)
            connection.commit()
        return User(user_id, username.strip().lower(), role, athlete_id, name)

    def authenticate(self, username: str, password: str) -> User | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT id, username, password_hash, role, athlete_id, display_name
                FROM users
                WHERE username = ? AND enabled = 1
                """,
                (username.strip().lower(),),
            ).fetchone()
        if row is None or not self.verify_password(password, row["password_hash"]):
            return None
        return User(
            int(row["id"]),
            row["username"],
            row["role"],
            row["athlete_id"],
            row["display_name"],
        )

    def create_session(self, user: User) -> str:
        nonce = secrets.token_urlsafe(32)
        payload = json.dumps(
            {"uid": user.id, "nonce": nonce}, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        payload_text = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
        signature = hmac.new(
            self.session_secret, payload_text.encode("ascii"), hashlib.sha256
        ).digest()
        token = payload_text + "." + base64.urlsafe_b64encode(signature).decode(
            "ascii"
        ).rstrip("=")
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with closing(self._connect()) as connection:
            connection.execute(
                "INSERT INTO sessions(token_digest, user_id) VALUES (?, ?)",
                (digest, user.id),
            )
            connection.commit()
        return token

    def get_session_user(self, token: str | None) -> User | None:
        if not token or "." not in token:
            return None
        payload_text, signature_text = token.rsplit(".", 1)
        try:
            expected = hmac.new(
                self.session_secret,
                payload_text.encode("ascii"),
                hashlib.sha256,
            ).digest()
            signature = base64.urlsafe_b64decode(signature_text + "===")
            if not hmac.compare_digest(expected, signature):
                return None
            payload = json.loads(
                base64.urlsafe_b64decode(payload_text + "===").decode("utf-8")
            )
            user_id = int(payload["uid"])
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return None
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT u.id, u.username, u.role, u.athlete_id, u.display_name
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_digest = ? AND u.enabled = 1
                """,
                (digest,),
            ).fetchone()
        if row is None or int(row["id"]) != user_id:
            return None
        return User(
            int(row["id"]),
            row["username"],
            row["role"],
            row["athlete_id"],
            row["display_name"],
        )

    def delete_session(self, token: str | None) -> None:
        if not token:
            return
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with closing(self._connect()) as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_digest = ?", (digest,)
            )
            connection.commit()

    def user_count(self) -> int:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM users").fetchone()
        return int(row["count"])

    def list_users(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT id, username, role, athlete_id, display_name, enabled
                FROM users ORDER BY username
                """
            ).fetchall()
        return [
            {**dict(row), "enabled": bool(row["enabled"])}
            for row in rows
        ]

    def get_user(self, user_id: int) -> User | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT id, username, role, athlete_id, display_name
                FROM users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return User(
            int(row["id"]),
            row["username"],
            row["role"],
            row["athlete_id"],
            row["display_name"],
        )

    def disable_user(self, user_id: int) -> bool:
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "UPDATE users SET enabled = 0 WHERE id = ?", (user_id,)
            )
            connection.commit()
        return cursor.rowcount > 0
