"""Export CSV candidate event frames beside each athlete's processed attempt."""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import cv2


INDEX_FIELDS = [
    "attempt_id",
    "event_name",
    "outcome",
    "candidate_start_frame",
    "candidate_end_frame",
    "visibility",
    "confidence",
    "source",
    "review_status",
    "note",
    "exported_frame_count",
    "frame_paths",
]


def _safe_segment(value: str, field: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", value) or value in {".", ".."}:
        raise ValueError(f"Invalid {field} in phase-event review CSV: {value!r}")
    return value


def _read_events(csv_path: Path) -> dict[tuple[str, str, str], list[dict[str, str]]]:
    grouped: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {
            "attempt_id", "athlete_id", "session_id", "video_path", "fps",
            "frame_count", "event_name", "candidate_start_frame",
            "candidate_end_frame", "outcome", "visibility", "confidence",
            "source", "review_status", "note",
        }
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"Phase-event review CSV is missing columns: {', '.join(sorted(missing))}"
            )

        for line_number, row in enumerate(reader, start=2):
            athlete_id = _safe_segment(row["athlete_id"], "athlete_id")
            session_id = _safe_segment(row["session_id"], "session_id")
            video_name = Path(row["video_path"].replace("\\", "/")).name
            if not video_name or Path(video_name).suffix.lower() not in {
                ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
            }:
                raise ValueError(
                    f"Invalid video_path on phase-event review CSV line {line_number}"
                )
            _safe_segment(row["event_name"], "event_name")
            try:
                float(row["fps"])
                frame_count = int(row["frame_count"])
                start = row["candidate_start_frame"].strip()
                end = row["candidate_end_frame"].strip()
                if frame_count <= 0 or bool(start) != bool(end):
                    raise ValueError
                if start and (int(start) < 0 or int(end) < int(start)):
                    raise ValueError
            except ValueError as exc:
                raise ValueError(
                    f"Invalid frame metadata on phase-event review CSV line {line_number}"
                ) from exc

            row["_video_name"] = video_name
            grouped[(athlete_id, session_id, Path(video_name).stem)].append(row)
    return grouped


def _expected_image_paths(
    output_dir: Path, rows: list[dict[str, str]]
) -> list[Path]:
    return [
        output_dir / row["event_name"] / f"frame_{frame_index:05d}.jpg"
        for row in rows
        if row["candidate_start_frame"].strip()
        for frame_index in range(
            int(row["candidate_start_frame"]),
            int(row["candidate_end_frame"]) + 1,
        )
    ]


def _index_rows(
    rows: list[dict[str, str]], output_dir: Path
) -> list[dict[str, str]]:
    result = []
    for row in rows:
        start = row["candidate_start_frame"].strip()
        end = row["candidate_end_frame"].strip()
        frame_paths = (
            ";".join(
                (Path(row["event_name"]) / f"frame_{frame_index:05d}.jpg").as_posix()
                for frame_index in range(int(start), int(end) + 1)
            )
            if start
            else ""
        )
        result.append({
            "attempt_id": row["attempt_id"],
            "event_name": row["event_name"],
            "outcome": row["outcome"],
            "candidate_start_frame": start,
            "candidate_end_frame": end,
            "visibility": row["visibility"],
            "confidence": row["confidence"],
            "source": row["source"],
            "review_status": row["review_status"],
            "note": row["note"],
            "exported_frame_count": str(int(end) - int(start) + 1) if start else "0",
            "frame_paths": frame_paths,
        })
    return result


def _write_index(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=INDEX_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def export_attempt_frames(
    root: Path,
    athlete_id: str,
    session_id: str,
    video_stem: str,
    rows: list[dict[str, str]],
) -> Path:
    attempt_dir = (
        root / "data" / "athletes" / athlete_id / session_id
        / "standing_power_position"
    )
    video_name = rows[0]["_video_name"]
    video = attempt_dir / "raw" / video_name
    if not video.is_file():
        raise FileNotFoundError(f"Source video not found for phase review: {video}")

    output_dir = attempt_dir / "processed" / f"{video_stem}_phase_event_review"
    index_path = output_dir / "index.csv"
    expected_images = _expected_image_paths(output_dir, rows)
    expected_index_rows = _index_rows(rows, output_dir)

    if output_dir.exists():
        existing_images = sorted(output_dir.rglob("*.jpg"))
        expected_existing = sorted(expected_images)
        if index_path.is_file():
            with index_path.open(encoding="utf-8-sig", newline="") as stream:
                existing_index_rows = list(csv.DictReader(stream))
        else:
            existing_index_rows = []
        for index_row in existing_index_rows:
            index_row["frame_paths"] = index_row.get("frame_paths", "").replace(
                "\\", "/"
            )
        if (
            index_path.is_file()
            and existing_images == expected_existing
            and all(path.is_file() for path in expected_images)
            and existing_index_rows == expected_index_rows
        ):
            print(f"Reusing complete phase-event frames: {output_dir}")
            return output_dir
        raise FileExistsError(
            "Phase-event review output already exists and is incomplete or differs "
            f"from the CSV; inspect before changing it: {output_dir}"
        )

    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened():
            raise ValueError(f"Could not open source video for phase review: {video}")
        source_fps = capture.get(cv2.CAP_PROP_FPS)
        source_frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        expected_fps = float(rows[0]["fps"])
        expected_frame_count = int(rows[0]["frame_count"])
        if (
            source_fps <= 0
            or source_frame_count != expected_frame_count
            or abs(source_fps - expected_fps) > max(0.1, expected_fps * 0.01)
        ):
            raise ValueError(
                f"Source video metadata does not match the phase-review CSV: {video}"
            )

        for row in rows:
            start_text = row["candidate_start_frame"].strip()
            if not start_text:
                continue
            start = int(start_text)
            end = int(row["candidate_end_frame"])
            if end >= source_frame_count:
                raise ValueError(
                    f"Candidate frame range {start}-{end} exceeds source video "
                    f"({source_frame_count} frames): {video}"
                )

        output_dir.mkdir(parents=True)
        for row in rows:
            start_text = row["candidate_start_frame"].strip()
            if not start_text:
                continue
            start = int(start_text)
            end = int(row["candidate_end_frame"])
            event_dir = output_dir / row["event_name"]
            event_dir.mkdir(exist_ok=True)
            for frame_index in range(start, end + 1):
                capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                success, frame = capture.read()
                if not success:
                    raise ValueError(
                        f"Could not decode frame {frame_index} from {video}"
                    )
                timestamp = frame_index / expected_fps
                cv2.putText(
                    frame,
                    f"{row['event_name']} | frame {frame_index} | {timestamp:.3f}s",
                    (20, 45),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2,
                )
                cv2.putText(
                    frame,
                    f"{row['outcome']} | {row['review_status']} | "
                    f"candidate {start}-{end}",
                    (20, 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (0, 255, 0),
                    2,
                )
                image_path = event_dir / f"frame_{frame_index:05d}.jpg"
                if not cv2.imwrite(str(image_path), frame):
                    raise OSError(f"Could not save phase-review frame: {image_path}")
    finally:
        capture.release()

    _write_index(index_path, expected_index_rows)
    print(f"Saved phase-event review frames: {output_dir}")
    return output_dir


def export_phase_event_frames(root: Path, csv_path: Path) -> list[Path]:
    grouped = _read_events(csv_path)
    return [
        export_attempt_frames(root, athlete_id, session_id, video_stem, rows)
        for (athlete_id, session_id, video_stem), rows in sorted(grouped.items())
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export every CSV candidate-range frame for human review."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("data/annotations/phase_event_review.csv"),
        help="Phase-event review CSV (default: data/annotations/phase_event_review.csv)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Project root directory",
    )
    args = parser.parse_args()
    csv_path = args.csv if args.csv.is_absolute() else args.root / args.csv
    export_phase_event_frames(args.root.resolve(), csv_path.resolve())


if __name__ == "__main__":
    main()
