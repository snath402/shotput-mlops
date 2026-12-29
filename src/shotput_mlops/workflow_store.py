from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


class WorkflowStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS upload_entries (
                    entry_id TEXT PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    technique TEXT NOT NULL,
                    attempt_id TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    throw_style TEXT NOT NULL,
                    throwing_hand TEXT NOT NULL,
                    camera_view TEXT NOT NULL,
                    camera_view_source TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    video_relpath TEXT NOT NULL,
                    config_relpath TEXT NOT NULL,
                    frame_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    release_frame INTEGER,
                    error TEXT,
                    created_by INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(athlete_id, session_id, technique, attempt_id)
                );
                CREATE TABLE IF NOT EXISTS coach_assignments (
                    coach_user_id INTEGER NOT NULL,
                    athlete_id TEXT NOT NULL,
                    assigned_by INTEGER NOT NULL,
                    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(coach_user_id, athlete_id)
                );
                """
            )
            connection.commit()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def create_entry(self, entry: dict[str, Any]) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO upload_entries (
                    entry_id, athlete_id, session_id, technique, attempt_id,
                    entry_date, throw_style, throwing_hand, camera_view,
                    camera_view_source, notes, video_relpath, config_relpath,
                    frame_count, status, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["entry_id"], entry["athlete_id"], entry["session_id"],
                    entry["technique"], entry["attempt_id"], entry["entry_date"],
                    entry["throw_style"], entry["throwing_hand"], entry["camera_view"],
                    entry["camera_view_source"], entry["notes"],
                    entry["video_relpath"], entry["config_relpath"],
                    entry["frame_count"], entry["status"], entry["created_by"],
                ),
            )
            connection.commit()

    def get_entry(self, entry_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM upload_entries WHERE entry_id = ?", (entry_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def list_entries(self, athlete_id: str | None = None) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            if athlete_id is None:
                rows = connection.execute(
                    "SELECT * FROM upload_entries ORDER BY entry_date DESC, created_at DESC"
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM upload_entries
                    WHERE athlete_id = ?
                    ORDER BY entry_date DESC, created_at DESC
                    """,
                    (athlete_id,),
                ).fetchall()
        return [dict(row) for row in rows]

    def list_review_queue(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM upload_entries
                WHERE status IN (
                    'awaiting_review', 'awaiting_annotation', 'ready_for_analysis',
                    'review_packet_created', 'processing', 'processing_rule', 'failed', 'not_supported'
                )
                ORDER BY created_at ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def update_review(
        self,
        entry_id: str,
        camera_view: str,
        camera_view_source: str,
        release_frame: int | None,
        status: str,
    ) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                UPDATE upload_entries
                SET camera_view = ?, camera_view_source = ?, release_frame = ?,
                    status = ?, error = NULL, updated_at = CURRENT_TIMESTAMP
                WHERE entry_id = ?
                """,
                (camera_view, camera_view_source, release_frame, status, entry_id),
            )
            connection.commit()

    def update_status(
        self, entry_id: str, status: str, error: str | None = None,
    ) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                UPDATE upload_entries
                SET status = ?, error = ?, updated_at = CURRENT_TIMESTAMP
                WHERE entry_id = ?
                """,
                (status, error, entry_id),
            )
            connection.commit()

    def assign_coach(self, coach_user_id: int, athlete_id: str, assigned_by: int) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO coach_assignments(coach_user_id, athlete_id, assigned_by)
                VALUES (?, ?, ?)
                ON CONFLICT(coach_user_id, athlete_id) DO NOTHING
                """,
                (coach_user_id, athlete_id, assigned_by),
            )
            connection.commit()

    def remove_coach_assignment(self, coach_user_id: int, athlete_id: str) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                DELETE FROM coach_assignments
                WHERE coach_user_id = ? AND athlete_id = ?
                """,
                (coach_user_id, athlete_id),
            )
            connection.commit()

    def coach_assignments(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT ca.coach_user_id, u.username AS coach_username,
                       ca.athlete_id, ca.assigned_at
                FROM coach_assignments ca
                JOIN users u ON u.id = ca.coach_user_id
                ORDER BY u.username, ca.athlete_id
                """
            ).fetchall()
        return [dict(row) for row in rows]
