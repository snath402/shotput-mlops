from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np


ATTEMPTS = (
    ("demo_throw_001", "session_demo_001", "2026-11-15", 0.0),
    ("demo_throw_002", "session_demo_002", "2026-12-01", 8.0),
)

SIGNAL_FIELDS = (
    "throw_knee_angle_deg",
    "support_knee_angle_deg",
    "throw_foot_speed_torso_lengths_s",
    "support_foot_speed_torso_lengths_s",
    "pelvis_axis_angle_deg",
    "shoulder_pelvis_separation_signed_deg",
    "shoulder_pelvis_separation_abs_deg",
    "throw_elbow_angle_deg",
    "throw_wrist_speed_torso_lengths_s",
    "support_elbow_angle_deg",
    "support_shoulder_speed_torso_lengths_s",
)


def _write_video(path: Path, attempt_number: int) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        30.0,
        (640, 360),
    )
    if not writer.isOpened():
        raise RuntimeError("Could not initialize synthetic demo video writer")
    try:
        for frame_index in range(61):
            image = np.full((360, 640, 3), (35, 29, 22), dtype=np.uint8)
            cv2.putText(
                image,
                "SYNTHETIC DEMO - NOT ATHLETE FOOTAGE",
                (24, 42),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.75,
                (180, 210, 255),
                2,
            )
            cv2.putText(
                image,
                f"Example throw {attempt_number} | frame {frame_index}",
                (24, 330),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (235, 235, 235),
                1,
            )
            x = 70 + frame_index * 7
            y = 235 - int(100 * math.sin(math.pi * frame_index / 60))
            cv2.circle(image, (x, y), 18, (45, 145, 245), -1)
            cv2.line(image, (40, 270), (600, 270), (120, 120, 120), 2)
            writer.write(image)
    finally:
        writer.release()


def _write_chart(path: Path, title: str, attempt_number: int) -> None:
    image = np.full((480, 800, 3), 255, dtype=np.uint8)
    cv2.putText(
        image,
        title,
        (36, 48),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (35, 45, 60),
        2,
    )
    cv2.putText(
        image,
        "SYNTHETIC PLACEHOLDER DATA",
        (36, 82),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (30, 95, 190),
        2,
    )
    cv2.line(image, (75, 405), (755, 405), (140, 140, 140), 1)
    cv2.line(image, (75, 120), (75, 405), (140, 140, 140), 1)
    points = []
    for index in range(31):
        x = 85 + index * 21
        y = 270 - int(90 * math.sin(index / 30 * math.pi) + attempt_number * 3)
        points.append((x, y))
    for first, second in zip(points, points[1:]):
        cv2.line(image, first, second, (40, 120, 175), 3)
    cv2.line(image, (415, 115), (415, 405), (40, 55, 215), 2)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write synthetic demo chart: {path}")


def _write_attempt(root: Path, attempt_number: int) -> tuple[dict[str, str], list[dict[str, str]]]:
    attempt_id, session_id, entry_date, offset = ATTEMPTS[attempt_number - 1]
    technique = "standing_power_position"
    attempt_dir = (
        root / "data" / "athletes" / "athlete_demo" / session_id / technique
    )
    raw = attempt_dir / "raw"
    annotations = attempt_dir / "annotations"
    processed = attempt_dir / "processed"
    for folder in (raw, annotations, processed):
        folder.mkdir(parents=True, exist_ok=True)

    video_path = raw / f"{attempt_id}.mp4"
    if not video_path.exists():
        _write_video(video_path, attempt_number)
    video_relative = video_path.relative_to(root).as_posix()
    annotation = {
        "schema_version": 1,
        "athlete_id": "athlete_demo",
        "session_id": session_id,
        "attempt_id": attempt_id,
        "entry_date": entry_date,
        "throw_style": "standing",
        "camera_view": "unknown",
        "camera_view_source": "unknown",
        "protocol": "standing_power_position",
        "video_path": video_relative,
        "throwing_hand": "right",
        "release_frame": 30,
        "window_before_seconds": 1.0,
        "window_after_seconds": 0.4,
        "exclude_landmarks": [],
        "limb_notes": "Synthetic example only; not a real athlete assessment.",
    }
    annotation_path = annotations / f"{attempt_id}.json"
    if not annotation_path.exists():
        annotation_path.write_text(json.dumps(annotation, indent=2), encoding="utf-8")

    manifest_path = processed / f"{attempt_id}_pipeline_manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(
            json.dumps({
                "attempt_id": attempt_id,
                "video": video_relative,
                "release_frame": 30,
            }, indent=2),
            encoding="utf-8",
        )
    report_path = processed / f"{attempt_id}_athlete_review.html"
    if not report_path.exists():
        report_path.write_text(
            "<html><body><h1>Synthetic demo attempt</h1>"
            "<p>Example values only. Not generated from athlete footage.</p></body></html>",
            encoding="utf-8",
        )
    profile_path = processed / f"{attempt_id}_review_profile.json"
    if not profile_path.exists():
        profile_path.write_text(
            json.dumps({
                "camera_view": "unknown",
                "camera_view_source": "unknown",
                "excluded_signals": {},
            }, indent=2),
            encoding="utf-8",
        )

    signal_path = processed / f"{attempt_id}_kinetic_chain_signals_v3.csv"
    if not signal_path.exists():
        with signal_path.open("w", newline="", encoding="utf-8") as output:
            fieldnames = [
                "athlete_id", "throwing_hand", "release_frame", "frame_index",
                "seconds_from_release", *SIGNAL_FIELDS,
            ]
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            for source_frame in range(43):
                seconds = (source_frame - 30) / 30.0
                phase = source_frame / 42.0 * math.pi
                values = {
                    "throw_knee_angle_deg": 145 + 22 * math.sin(phase) + offset,
                    "support_knee_angle_deg": 158 + 14 * math.sin(phase + 0.3) + offset / 2,
                    "throw_foot_speed_torso_lengths_s": 0.2 + 1.7 * math.sin(phase),
                    "support_foot_speed_torso_lengths_s": 0.15 + 1.1 * math.sin(phase + 0.4),
                    "pelvis_axis_angle_deg": 5 + 13 * math.sin(phase + 0.2),
                    "shoulder_pelvis_separation_signed_deg": 11 * math.sin(phase + 0.6),
                    "shoulder_pelvis_separation_abs_deg": abs(11 * math.sin(phase + 0.6)),
                    "throw_elbow_angle_deg": 105 + 25 * math.sin(phase + 0.5),
                    "throw_wrist_speed_torso_lengths_s": 0.3 + 2.2 * math.sin(phase),
                    "support_elbow_angle_deg": 122 + 15 * math.sin(phase + 0.7),
                    "support_shoulder_speed_torso_lengths_s": 0.2 + 1.6 * math.sin(phase + 0.8),
                }
                writer.writerow({
                    "athlete_id": "athlete_demo",
                    "throwing_hand": "right",
                    "release_frame": "30",
                    "frame_index": str(source_frame),
                    "seconds_from_release": f"{seconds:.3f}",
                    **{field: f"{value:.4f}" for field, value in values.items()},
                })

    hip_quality_path = processed / f"{attempt_id}_hip_proxy_quality.csv"
    if not hip_quality_path.exists():
        with hip_quality_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(
                output,
                fieldnames=["frame_index", "angle_usable", "angle_quality"],
            )
            writer.writeheader()
            writer.writerows({
                "frame_index": str(frame),
                "angle_usable": "True",
                "angle_quality": "synthetic_demo",
            } for frame in range(43))

    for asset, title in (
        ("knee_angles_release_aligned", "Synthetic knee angle example"),
        ("kinetic_chain_individual_review_v2", "Synthetic movement signals example"),
        ("kinetic_chain_frames_individual", "Synthetic frame review placeholder"),
    ):
        chart_path = processed / f"{attempt_id}_{asset}.png"
        if not chart_path.exists():
            _write_chart(chart_path, title, attempt_number)

    event_rows = [
        {
            "attempt_id": attempt_id,
            "athlete_id": "athlete_demo",
            "session_id": session_id,
            "video_path": video_relative,
            "frame_count": "61",
            "event_name": "movement_initiation",
            "outcome": "visible",
            "candidate_start_frame": "12",
            "candidate_end_frame": "18",
            "visibility": "synthetic_demo",
            "confidence": "0.8",
            "source": "synthetic_demo",
            "review_status": "example_only",
            "note": "Synthetic demonstration label; not a reviewed athlete event.",
        },
        {
            "attempt_id": attempt_id,
            "athlete_id": "athlete_demo",
            "session_id": session_id,
            "video_path": video_relative,
            "frame_count": "61",
            "event_name": "release",
            "outcome": "visible",
            "candidate_start_frame": "30",
            "candidate_end_frame": "30",
            "visibility": "synthetic_demo",
            "confidence": "1.0",
            "source": "synthetic_demo",
            "review_status": "example_only",
            "note": "Synthetic example frame; not a human-confirmed athlete label.",
        },
    ]
    return annotation, event_rows


def seed_demo_data(root: Path) -> None:
    """Create reproducible, clearly synthetic review artifacts for the public demo."""
    root.mkdir(parents=True, exist_ok=True)
    docs = root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    progress_path = docs / "project_progress_log.csv"
    if not progress_path.exists():
        with progress_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "entry_id", "date_or_period", "phase", "task",
                    "what_was_done", "status", "next_action",
                ],
            )
            writer.writeheader()
            writer.writerow({
                "entry_id": "DEMO-001",
                "date_or_period": "2026-12-01",
                "phase": "showcase",
                "task": "Synthetic dashboard data",
                "what_was_done": "Generated non-athlete example records.",
                "status": "Demo",
                "next_action": "Replace only with consented data in a private deployment.",
            })
    backlog_path = docs / "jira_backlog_import.csv"
    if not backlog_path.exists():
        with backlog_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "Issue Type", "Summary", "Description",
                    "Priority", "Status", "Labels",
                ],
            )
            writer.writeheader()
            writer.writerows([
                {
                    "Issue Type": "Task",
                    "Summary": "Review synthetic throw example",
                    "Description": "Show release-aligned evidence with explicit uncertainty.",
                    "Priority": "Medium",
                    "Status": "Done",
                    "Labels": "demo",
                },
                {
                    "Issue Type": "Task",
                    "Summary": "Collect independent coach annotations",
                    "Description": "A future validation activity; no athlete data in this demo.",
                    "Priority": "Low",
                    "Status": "To Do",
                    "Labels": "validation",
                },
            ])

    annotations: list[dict[str, str]] = []
    for attempt_number in range(1, len(ATTEMPTS) + 1):
        _, events = _write_attempt(root, attempt_number)
        annotations.extend(events)
    annotation_root = root / "data" / "annotations"
    annotation_root.mkdir(parents=True, exist_ok=True)
    for filename, rows, fields in (
        (
            "phase_event_review.csv",
            annotations,
            [
                "attempt_id", "athlete_id", "session_id", "video_path",
                "frame_count", "event_name", "outcome", "candidate_start_frame",
                "candidate_end_frame", "visibility", "confidence", "source",
                "review_status", "note",
            ],
        ),
        (
            "pose_reliability_audit.csv",
            [
                {
                    "athlete_id": "athlete_demo",
                    "session_id": session_id,
                    "video_path": f"data/athletes/athlete_demo/{session_id}/standing_power_position/raw/{attempt_id}.mp4",
                    "camera_view": "unknown",
                    "camera_view_status": "synthetic demo",
                    "signal": "throwing_knee",
                    "analysis_window": "0-42",
                    "visibility_evidence": "synthetic placeholder",
                    "availability": "variable",
                    "usability": "example_only",
                    "reason_or_note": "Fictional values; not analyzed from video.",
                }
                for attempt_id, session_id, _, _ in ATTEMPTS
            ],
            [
                "athlete_id", "session_id", "video_path", "camera_view",
                "camera_view_status", "signal", "analysis_window",
                "visibility_evidence", "availability", "usability", "reason_or_note",
            ],
        ),
    ):
        path = annotation_root / filename
        if not path.exists():
            with path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
