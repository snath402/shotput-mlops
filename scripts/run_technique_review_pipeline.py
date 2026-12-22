"""Create a local review packet from an explicitly selected non-standing attempt."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import cv2

from shotput_mlops.technique_pipeline import (
    NON_STANDING_PHASE_LABELS,
    build_technique_review_report,
)
from shotput_mlops.techniques import (
    CONFIRMATION_PROVENANCES,
    TECHNIQUE_PROTOCOLS,
    select_protocol,
)

_VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
_NON_STANDING_PROTOCOL_IDS = tuple(
    protocol.id
    for protocol in TECHNIQUE_PROTOCOLS
    if protocol.family in NON_STANDING_PHASE_LABELS
)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_config(config_path: Path) -> dict[str, Any]:
    try:
        value = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read pipeline config {config_path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError("Pipeline config must be a JSON object")
    return value


def _resolve_video(config: dict[str, Any], config_path: Path, root: Path) -> Path:
    video_path_value = config.get("video_path")
    if not isinstance(video_path_value, str) or not video_path_value.strip():
        raise ValueError("video_path must be a non-empty project-relative path")
    relative_video = Path(video_path_value)
    if (
        relative_video.is_absolute()
        or relative_video.drive
        or ".." in relative_video.parts
    ):
        raise ValueError("video_path must remain inside the project root")
    video_path = (root / relative_video).resolve()
    resolved_root = root.resolve()
    try:
        video_path.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("video_path resolves outside the project root") from error

    resolved_config = config_path.resolve()
    try:
        resolved_config.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("Config resolves outside the project root") from error
    if resolved_config.parent.name != "annotations":
        raise ValueError("The config must be inside this attempt's annotations folder")
    attempt_dir = resolved_config.parent.parent
    expected_raw = (attempt_dir / "raw").resolve()
    if video_path.parent != expected_raw:
        raise ValueError("The source video must be in this attempt's raw folder")
    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")
    return video_path


def _resolve_initialization_video(
    config_path: Path,
    root: Path,
    source_video: Path | None = None,
) -> Path:
    resolved_root = root.resolve()
    resolved_config = config_path.resolve()
    try:
        resolved_config.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("Config resolves outside the project root") from error
    if resolved_config.parent.name != "annotations":
        raise ValueError("The config must be inside this attempt's annotations folder")
    raw_dir = (resolved_config.parent.parent / "raw").resolve()
    if source_video is None:
        matching_videos = sorted(
            video for video in raw_dir.glob(f"{resolved_config.stem}.*")
            if video.is_file() and video.suffix.lower() in _VIDEO_EXTENSIONS
        )
        if not matching_videos:
            raise FileNotFoundError(
                "No source video matching the config filename stem was found in "
                f"{raw_dir}"
            )
        if len(matching_videos) > 1:
            raise ValueError(
                "Multiple source videos match the config filename stem; keep one "
                f"matching clip in {raw_dir}"
            )
        video_path = matching_videos[0].resolve()
    else:
        candidate = source_video
        if not candidate.is_absolute():
            candidate = root / candidate
        video_path = candidate.resolve()
        if video_path.suffix.lower() not in _VIDEO_EXTENSIONS:
            raise ValueError("source_video must use a supported video file extension")
        if video_path.parent != raw_dir:
            raise ValueError(
                "source_video must be in the attempt's raw folder"
            )
        if not video_path.is_file():
            raise FileNotFoundError(f"Source video not found: {video_path}")
    try:
        video_path.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("Source video resolves outside the project root") from error
    return video_path


def _inspect_video(video_path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    with video_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)

    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()
    if not math.isfinite(fps) or fps <= 0 or frame_count < 1 or width < 1 or height < 1:
        raise ValueError(f"Video metadata is incomplete or invalid: {video_path}")
    return {
        "sha256": digest.hexdigest(),
        "fps": fps,
        "frame_count": frame_count,
        "width": width,
        "height": height,
    }


def initialize_review_config(
    config_path: Path,
    *,
    root: Path | None = None,
    protocol_id: str,
    context: str,
    confirmation_provenance: str,
    approach_source: str,
    reviewer_id: str,
    camera_id: str,
    camera_view: str,
    source_video: Path | None = None,
    attempt_id: str | None = None,
) -> Path:
    """Write an explicit starter config without inferring technique or events."""
    root = _project_root() if root is None else root.resolve()
    config_path = config_path.resolve()
    if config_path.exists():
        raise FileExistsError(f"Refusing to overwrite an existing config: {config_path}")
    video_path = _resolve_initialization_video(config_path, root, source_video)
    selection = select_protocol(
        protocol_id,
        context,
        confirmation_provenance,
    )
    if selection.protocol.family not in NON_STANDING_PHASE_LABELS:
        raise ValueError("Initialization supports registered non-standing protocols only")
    if approach_source not in ("human_reviewer", "coach_confirmed"):
        raise ValueError("approach_source must be human_reviewer or coach_confirmed")
    if not reviewer_id.strip():
        raise ValueError("reviewer_id cannot be empty")
    if not camera_id.strip():
        raise ValueError("camera_id cannot be empty")
    if camera_view not in ("side", "front", "rear", "oblique", "unknown"):
        raise ValueError("camera_view is unsupported")
    evidence_attempt_id = video_path.stem if attempt_id is None else attempt_id
    if not evidence_attempt_id.strip():
        raise ValueError("attempt_id cannot be empty")

    source = _inspect_video(video_path)
    config = {
        "schema_version": 1,
        "attempt_id": evidence_attempt_id,
        "protocol_id": selection.protocol.id,
        "context": selection.context,
        "confirmation_provenance": selection.confirmation_provenance,
        "video_path": video_path.relative_to(root).as_posix(),
        "evidence": {
            "attempt_id": evidence_attempt_id,
            "reviewer_id": reviewer_id,
            "context": selection.context,
            "approach": selection.protocol.family,
            "approach_source": approach_source,
            "variant": None,
            "throwing_hand": "unknown",
            "recovery": "unknown",
            "camera": {
                "camera_id": camera_id,
                "view": camera_view,
                "fps": source["fps"],
            },
            "frame_count": source["frame_count"],
            "visible_phase_coverage": [],
            "events": [],
            "seated_setup": None,
            "holding_bar": None,
            "landmarks": [],
        },
    }

    config_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with config_path.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(config, output, indent=2, ensure_ascii=False)
            output.write("\n")
    except FileExistsError as error:
        raise FileExistsError(
            f"Refusing to overwrite an existing config: {config_path}"
        ) from error
    return config_path


def run(
    config_path: Path,
    root: Path | None = None,
    run_id: str | None = None,
) -> Path:
    if run_id is not None and (
        not re.fullmatch(r"[A-Za-z0-9_-]+", run_id)
        or run_id in {".", ".."}
    ):
        raise ValueError("run_id must use only letters, numbers, underscores, or hyphens")
    root = _project_root() if root is None else root.resolve()
    config_path = config_path.resolve()
    config = _load_config(config_path)
    video_path = _resolve_video(config, config_path, root)
    source = _inspect_video(video_path)
    report = build_technique_review_report(
        config,
        video_name=video_path.name,
        video_sha256=source["sha256"],
        video_frame_count=source["frame_count"],
        video_fps=source["fps"],
        video_width=source["width"],
        video_height=source["height"],
    )
    report["review_run_id"] = run_id or "initial"

    attempt_dir = config_path.parent.parent
    output_dir = attempt_dir / "processed"
    output_dir.mkdir(parents=True, exist_ok=True)
    if output_dir.resolve().parent != attempt_dir.resolve():
        raise ValueError("The processed folder must remain inside this attempt folder")
    run_suffix = "" if run_id is None else f"_{run_id}"
    output_path = output_dir / f"{video_path.stem}{run_suffix}_technique_review.json"
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(report, output, indent=2, ensure_ascii=False)
            output.write("\n")
    except FileExistsError as error:
        raise FileExistsError(
            f"Refusing to overwrite an existing review packet: {output_path}"
        ) from error
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a review-only packet for a non-standing shot-put attempt."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--run-id",
        help="Create a separately named packet after annotations change; never overwrites.",
    )
    parser.add_argument(
        "--initialize",
        action="store_true",
        help="Create a starter config instead of running the review pipeline.",
    )
    parser.add_argument("--protocol-id", choices=_NON_STANDING_PROTOCOL_IDS)
    parser.add_argument("--context", choices=("competition", "training"))
    parser.add_argument(
        "--confirmation-provenance",
        choices=CONFIRMATION_PROVENANCES,
    )
    parser.add_argument(
        "--approach-source",
        choices=("human_reviewer", "coach_confirmed"),
    )
    parser.add_argument("--reviewer-id")
    parser.add_argument("--camera-id")
    parser.add_argument(
        "--source-video",
        type=Path,
        help="Explicit video path for an existing attempt when config and clip stems differ.",
    )
    parser.add_argument(
        "--camera-view",
        choices=("side", "front", "rear", "oblique", "unknown"),
    )
    parser.add_argument("--attempt-id")
    args = parser.parse_args()
    if args.initialize:
        if args.run_id is not None:
            parser.error("--run-id can only be used when running an existing config")
        required = (
            "protocol_id", "context", "confirmation_provenance",
            "approach_source", "reviewer_id", "camera_id", "camera_view",
        )
        missing = [name for name in required if getattr(args, name) is None]
        if missing:
            parser.error(
                "--initialize requires: "
                + ", ".join(
                    "--" + name.replace("_", "-")
                    for name in missing
                )
            )
        output = initialize_review_config(
            args.config,
            protocol_id=args.protocol_id,
            context=args.context,
            confirmation_provenance=args.confirmation_provenance,
            approach_source=args.approach_source,
            reviewer_id=args.reviewer_id,
            camera_id=args.camera_id,
            camera_view=args.camera_view,
            source_video=args.source_video,
            attempt_id=args.attempt_id,
        )
        print(f"Starter review config created: {output}")
        print(
            "Review the source clip and fill in the human-observed evidence "
            "before running again."
        )
        return
    initialization_options = (
        args.protocol_id, args.context, args.confirmation_provenance,
        args.approach_source, args.reviewer_id, args.camera_id,
        args.camera_view, args.source_video, args.attempt_id, args.run_id,
    )
    if any(value is not None for value in initialization_options):
        parser.error("Protocol and reviewer options require --initialize")
    output = run(args.config, run_id=args.run_id)
    print(f"Review-only packet created: {output}")


if __name__ == "__main__":
    main()
