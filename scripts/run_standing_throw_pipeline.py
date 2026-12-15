"""Orchestrate the current standing-throw workflow for one attempt."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2

from shotput_mlops.multiview import camera_view_gate, validate_camera_view_record

THROW_STYLES = ("standing", "half_glide", "half_spin", "rotational", "other")
CAMERA_VIEWS = ("side", "front", "rear", "oblique", "unknown")


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_path(value: str, root: Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def confirm_throw_style(value: str | None = None) -> str | None:
    if value is not None:
        if value not in THROW_STYLES:
            raise ValueError(f"throw_style must be one of: {', '.join(THROW_STYLES)}")
        return value
    if not sys.stdin.isatty():
        return None

    print("Confirm the throw style from the sampled review frames.")
    print("Options: standing, half_glide, half_spin, rotational, other")
    while True:
        selected = input("Throw style: ").strip().lower()
        if selected in THROW_STYLES:
            return selected
        print(f"Choose one of: {', '.join(THROW_STYLES)}")


def confirm_camera_view(value: str | None = None) -> str | None:
    if value is not None:
        if value not in CAMERA_VIEWS:
            raise ValueError(f"camera_view must be one of: {', '.join(CAMERA_VIEWS)}")
        return value
    if not sys.stdin.isatty():
        # Leave the view unrecorded so analysis stays blocked until a person sets it.
        return None

    print("Record the camera view from the sampled review frames.")
    print(f"Options: {', '.join(CAMERA_VIEWS)}")
    while True:
        selected = input("Camera view: ").strip().lower().replace("-", "_")
        if selected in CAMERA_VIEWS:
            return selected
        print(f"Choose one of: {', '.join(CAMERA_VIEWS)}")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_step(label: str, command: list[str], root: Path) -> None:
    print(f"\n=== {label} ===", flush=True)
    subprocess.run(command, cwd=root, check=True)


def run_stage(label: str, command: list[str], root: Path, expected: list[Path]) -> None:
    """Skip a complete previous stage; stop safely if its outputs are partial."""
    present = [path.exists() for path in expected]
    if all(present):
        print(f"\n=== Reusing completed stage: {label} ===")
        return
    if any(present):
        partial = [str(path) for path, exists in zip(expected, present) if exists]
        raise FileExistsError(
            f"Stage has partial outputs; inspect before continuing: {', '.join(partial)}"
        )
    run_step(label, command, root)


def save_release_review_frames(
    video: Path,
    output_dir: Path,
    start_frame: int,
    end_frame: int,
    fps: float,
) -> None:
    """Save every source frame in the human-confirmed release analysis window."""
    expected = [
        output_dir / f"frame_{frame_index:05d}.jpg"
        for frame_index in range(start_frame, end_frame + 1)
    ]
    present = [path.is_file() for path in expected]
    if all(present):
        print(f"Reusing release-review frames: {output_dir}")
        return
    if any(present):
        raise FileExistsError(
            "Release-review frame folder is partial; inspect before continuing: "
            f"{output_dir}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened():
            raise ValueError(f"Could not open video for release review: {video}")
        for frame_index, output_path in zip(
            range(start_frame, end_frame + 1), expected
        ):
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            success, frame = capture.read()
            if not success:
                raise ValueError(
                    f"Could not decode release-review frame {frame_index} from {video}"
                )
            cv2.putText(
                frame,
                f"frame {frame_index} | {frame_index / fps:.3f} seconds",
                (20, 50),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (0, 255, 0),
                2,
            )
            if not cv2.imwrite(str(output_path), frame):
                raise OSError(f"Could not save release-review frame: {output_path}")
    finally:
        capture.release()


def prepare_new_attempt(
    config_path: Path,
    root: Path,
    throw_style: str | None = None,
    camera_view: str | None = None,
) -> None:
    """Prepare one clip; with multiple clips, match the config filename to its stem."""
    attempt_dir = config_path.parent.parent
    raw_dir = attempt_dir / "raw"
    if not raw_dir.is_dir():
        raise NotADirectoryError(f"Attempt raw folder not found: {raw_dir}")

    video_suffixes = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
    videos = sorted(
        path for path in raw_dir.iterdir()
        if path.is_file() and path.suffix.lower() in video_suffixes
    )
    if not videos:
        raise FileNotFoundError(f"No supported video clips found in {raw_dir}")

    matching_videos = [video for video in videos if video.stem == config_path.stem]
    if len(matching_videos) == 1:
        video = matching_videos[0]
    elif len(matching_videos) > 1:
        matches = ", ".join(video.name for video in matching_videos)
        raise ValueError(
            f"More than one video matches config '{config_path.name}': {matches}. "
            "Give each clip a unique filename stem."
        )
    elif len(videos) == 1:
        # Preserve the original first-run behavior for a folder with one clip.
        video = videos[0]
    else:
        available = ", ".join(video.name for video in videos)
        raise ValueError(
            f"Could not match config '{config_path.name}' to a video in {raw_dir}. "
            "When raw contains multiple clips, name the config after its video stem "
            "(for example, throw_002.json for throw_002.mp4). "
            f"Available clips: {available}"
        )
    processed = attempt_dir / "processed"
    inventory = processed / f"{video.stem}_video_inventory.csv"
    frame_dir = processed / f"{video.stem}_frames"
    existing = [str(path) for path in (inventory, frame_dir) if path.exists()]
    if existing:
        raise FileExistsError(
            "Bootstrap will not overwrite existing outputs:\n" + "\n".join(existing)
        )

    processed.mkdir(parents=True, exist_ok=True)
    frame_dir.mkdir(parents=True, exist_ok=True)
    run_step("1/2 Video inventory", [
        sys.executable, "-m", "shotput_mlops.intake", str(video),
        "--output", str(inventory),
    ], root)
    run_step("2/2 Sample frames for release review", [
        sys.executable, str(root / "scripts" / "sample_frames.py"), str(video),
        "--output-dir", str(frame_dir), "--interval-seconds", "0.5",
    ], root)

    throw_style = confirm_throw_style(throw_style)
    camera_view = confirm_camera_view(camera_view)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    starter = {
        "schema_version": 1,
        "athlete_id": attempt_dir.parent.parent.name,
        "session_id": attempt_dir.parent.name,
        "attempt_id": config_path.stem,
        "throw_style": throw_style,
        "camera_view": camera_view,
        "camera_view_source": (
            None if camera_view is None
            else "human_confirmed" if camera_view != "unknown" else "unknown"
        ),
        "protocol": (
            "standing_power_position" if throw_style == "standing" else None
        ),
        "video_path": video.relative_to(root).as_posix(),
        "throwing_hand": None,
        "release_frame": None,
        "window_before_seconds": 1.0,
        "window_after_seconds": 1.0,
        "exclude_landmarks": [],
        "limb_notes": "",
    }
    config_path.write_text(json.dumps(starter, indent=2), encoding="utf-8")
    print(f"\nPreparation complete. Starter config: {config_path}")
    print(f"Review sampled images in: {frame_dir}")
    if camera_view is None:
        print(
            "Record camera_view from the sampled images before running analysis "
            f"({', '.join(CAMERA_VIEWS)}), and set camera_view_source to "
            "human_confirmed (or unknown when camera_view is unknown)."
        )
    if throw_style is None:
        print("Confirm throw_style in the JSON before running analysis.")
        return
    if throw_style != "standing":
        print(
            f"Recorded {throw_style}; the current analysis pipeline supports "
            "standing throws only."
        )
        return
    print("Fill in throwing_hand and the human-confirmed release_frame in the JSON.")
    print("Then run this same pipeline command again to continue the analysis.")

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the standing-throw analysis workflow for one attempt."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--throw-style", choices=THROW_STYLES)
    parser.add_argument("--camera-view", choices=CAMERA_VIEWS)
    args = parser.parse_args()

    root = project_root()
    config_path = resolve_path(str(args.config), root)
    if not config_path.is_file():
        prepare_new_attempt(
            config_path, root, args.throw_style, args.camera_view
        )
        return
    config = json.loads(config_path.read_text(encoding="utf-8"))

    required = (
        "athlete_id", "session_id", "attempt_id", "protocol", "video_path",
        "throwing_hand", "release_frame",
    )
    missing = [field for field in required if field not in config]
    if missing:
        raise ValueError(f"Attempt config is missing fields: {', '.join(missing)}")
    throw_style = config.get("throw_style")
    if throw_style is not None and throw_style not in THROW_STYLES:
        raise ValueError(f"Unsupported throw_style: {throw_style}")
    if throw_style is not None and throw_style != "standing":
        raise ValueError(
            f"This attempt is labeled {throw_style}; the current analysis "
            "pipeline supports standing throws only."
        )
    if throw_style is None and config.get("protocol") != "standing_power_position":
        raise ValueError("Confirm throw_style as standing before running analysis.")
    camera_view = config.get("camera_view")
    camera_view_source = config.get("camera_view_source")
    validate_camera_view_record(camera_view, camera_view_source)
    view_gate = camera_view_gate(camera_view, camera_view_source)
    if config["protocol"] != "standing_power_position":
        raise ValueError("This pipeline currently supports standing_power_position only.")
    if config["throwing_hand"] not in ("left", "right"):
        raise ValueError("throwing_hand must be 'left' or 'right'.")
    if type(config["release_frame"]) is not int or config["release_frame"] < 0:
        raise ValueError("release_frame must be a non-negative, human-confirmed integer.")

    video = resolve_path(config["video_path"], root)
    if not video.is_file():
        raise FileNotFoundError(f"Video not found: {video}")
    if video.parent.name.lower() != "raw":
        raise ValueError("The source video must be inside this attempt's raw folder.")

    attempt_dir = video.parent.parent
    processed = attempt_dir / "processed"
    stem = video.stem
    athlete_id = str(config["athlete_id"])
    hand = str(config["throwing_hand"])
    release = config["release_frame"]
    before = float(config.get("window_before_seconds", 1.0))
    after = float(config.get("window_after_seconds", 0.4))
    if before <= 0 or after < 0:
        raise ValueError("window_before_seconds must be positive; after must be non-negative.")

    model = root / "models" / "pose_landmarker_lite.task"
    if not model.is_file():
        raise FileNotFoundError(f"Pose model not found: {model}")

    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened():
            raise ValueError(f"Could not open video: {video}")
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()

    if min(fps, frame_count, width, height) <= 0:
        raise ValueError("Video metadata is incomplete.")
    if release >= frame_count:
        raise ValueError(f"Release frame {release} exceeds last frame {frame_count - 1}.")

    start = max(0, release - round(before * fps))
    end = min(frame_count - 1, release + round(after * fps))
    window = f"{start:05d}_{end:05d}"

    inventory = processed / f"{stem}_video_inventory.csv"
    frame_dir = processed / f"{stem}_frames"
    pose_csv = processed / f"{stem}_pose_window_{window}_with_feet.csv"
    knee_csv = processed / f"{stem}_knee_angles_{window}.csv"
    knee_plot = processed / f"{stem}_knee_angles_release_aligned.png"
    hip_csv = processed / f"{stem}_hip_proxy_{window}.csv"
    signals_csv = processed / f"{stem}_kinetic_chain_signals_v3.csv"
    signals_plot = processed / f"{stem}_kinetic_chain_signals_v3.png"
    individual_plot = processed / f"{stem}_kinetic_chain_individual_review_v2.png"
    frames_plot = processed / f"{stem}_kinetic_chain_frames_individual.png"
    report_path = processed / f"{stem}_athlete_review.html"
    runtime_config = processed / f"{stem}_pipeline_runtime_config.json"
    manifest = processed / f"{stem}_pipeline_manifest.json"

    outputs = [
        pose_csv, knee_csv, knee_plot, hip_csv, signals_csv, signals_plot,
        individual_plot, frames_plot, report_path, runtime_config, manifest,
    ]
    all_outputs = [inventory, frame_dir, *outputs]
    processed.mkdir(parents=True, exist_ok=True)

    if manifest.is_file():
        existing_manifest = json.loads(manifest.read_text(encoding="utf-8"))
        if existing_manifest.get("video_sha256") != sha256_file(video):
            raise ValueError(
                f"The source video changed after this pipeline completed: {manifest}. "
                "Use a new attempt stem to keep outputs separate."
            )
        if (
            existing_manifest.get("release_frame") != release
            or existing_manifest.get("throwing_hand") != hand
        ):
            raise ValueError(
                f"The attempt annotations differ from the completed run: {manifest}. "
                "Use a new attempt stem to keep outputs separate."
            )
        raise FileExistsError(
            f"Pipeline is already complete and will not reuse or overwrite outputs: {manifest}"
        )

    stage_outputs = [
        pose_csv, knee_csv, knee_plot, hip_csv, signals_csv, signals_plot,
        individual_plot, frames_plot, report_path,
    ]
    if not runtime_config.is_file():
        untracked_outputs = [str(path) for path in stage_outputs if path.exists()]
        if untracked_outputs:
            raise FileExistsError(
                "Generated artifacts exist without a matching runtime config; "
                "the pipeline will not treat them as current outputs:\n"
                + "\n".join(untracked_outputs)
            )

    athlete_runtime = {
        "athlete_id": athlete_id,
        "throwing_hand": hand,
        "release_frame": release,
        "hip_proxy_csv": str(hip_csv.relative_to(attempt_dir)).replace("\\", "/"),
        "exclude_landmarks": config.get("exclude_landmarks", []),
        "limb_note": str(config.get("limb_notes", "")),
        "camera_view": camera_view,
        "camera_view_source": camera_view_source,
    }
    runtime = {
        "pipeline_version": 2,
        "source_video_sha256": sha256_file(video),
        "window_before_seconds": before,
        "window_after_seconds": after,
        "output_csv": str(signals_csv.relative_to(root)).replace("\\", "/"),
        "athletes": [athlete_runtime],
    }
    if runtime_config.is_file():
        existing_runtime = json.loads(runtime_config.read_text(encoding="utf-8"))
        if existing_runtime != runtime:
            raise ValueError(
                f"Saved runtime config differs from this attempt: {runtime_config}. "
                "The pipeline will not reuse artifacts from a different run. "
                "Use a new attempt stem to keep outputs separate."
            )
    else:
        runtime_config.write_text(json.dumps(runtime, indent=2), encoding="utf-8")

    print(
        f"{athlete_id} | {config['attempt_id']} | {hand} hand | "
        f"{width}x{height} | {fps:.3f} FPS | {frame_count} frames"
    )
    print(f"Human-confirmed release: {release}; analysis window: {start}-{end}")
    print(
        f"Camera view: {camera_view} ({camera_view_source.replace('_', ' ')}); "
        f"view-sensitive measurements: {view_gate['status'].replace('_', ' ')}"
    )
    if view_gate["status"] != "qualified":
        print(f"Note: {view_gate['reason']}")

    if inventory.is_file():
        print(f"1/8 Reusing prepared inventory: {inventory}")
    else:
        run_step("1/10 Video inventory", [
            sys.executable, "-m", "shotput_mlops.intake", str(video),
            "--output", str(inventory),
        ], root)

    frame_dir.mkdir(parents=True, exist_ok=True)
    if any(frame_dir.iterdir()):
        print(f"2/8 Reusing prepared sample frames: {frame_dir}")
    else:
        run_step("2/10 Sample frames", [
            sys.executable, str(root / "scripts" / "sample_frames.py"), str(video),
            "--output-dir", str(frame_dir), "--interval-seconds", "0.5",
        ], root)
    release_review_dir = frame_dir / "release_review" / "analysis_window"
    save_release_review_frames(video, release_review_dir, start, end, fps)
    run_stage("3/10 Track pose landmarks", [
        sys.executable, str(root / "scripts" / "track_pose_window.py"),
        "--video", str(video), "--output", str(pose_csv), "--model", str(model),
        "--start-frame", str(start), "--end-frame", str(end),
    ], root, [pose_csv])
    run_stage("4/10 Calculate knee-angle proxies", [
        sys.executable, str(root / "scripts" / "compute_knee_angles.py"),
        "--input", str(pose_csv), "--output", str(knee_csv),
        "--frame-width", str(width), "--frame-height", str(height),
    ], root, [knee_csv])
    run_stage("5/10 Calculate pelvis/shoulder proxies", [
        sys.executable, str(root / "scripts" / "compute_hip_pivot_proxy.py"),
        "--input", str(pose_csv), "--output", str(hip_csv),
        "--frame-width", str(width), "--frame-height", str(height),
    ], root, [hip_csv])

    run_stage("6/10 Calculate release-aligned movement signals", [
        sys.executable, str(root / "scripts" / "compute_kinetic_chain_signals.py"),
        "--config", str(runtime_config), "--plot-output", str(signals_plot),
    ], root, [signals_csv, signals_plot])
    run_stage("7/10 Plot knee angles", [
        sys.executable, str(root / "scripts" / "plot_knee_angles.py"),
        "--input", str(knee_csv), "--output", str(knee_plot),
        "--throwing-hand", hand, "--release-frame", str(release),
        "--fps", str(fps), "--before-seconds", str(before),
        "--after-seconds", str(after),
    ], root, [knee_plot])
    run_stage("8/10 Plot individual movement signals", [
        sys.executable, str(root / "scripts" / "plot_individual_kinetic_chain_signals.py"),
        "--config", str(runtime_config),
    ], root, [individual_plot])
    run_stage("9/10 Create the athlete's annotated frame panel", [
        sys.executable, str(root / "scripts" / "plot_kinetic_chain_frames.py"),
        "--config", str(runtime_config), "--athlete-id", athlete_id,
        "--output", str(frames_plot),
    ], root, [frames_plot])

    run_stage("10/10 Create plain-language attempt report", [
        sys.executable, str(root / "scripts" / "generate_attempt_report.py"),
        "--config", str(config_path),
    ], root, [report_path])

    manifest_data = {
        "pipeline_version": 1,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "athlete_id": athlete_id,
        "session_id": config["session_id"],
        "attempt_id": config["attempt_id"],
        "protocol": config["protocol"],
        "throwing_hand": hand,
        "camera_view": camera_view,
        "camera_view_source": camera_view_source,
        "camera_view_gate": view_gate,
        "release_frame": release,
        "video": str(video.relative_to(root)).replace("\\", "/"),
        "video_sha256": sha256_file(video),
        "video_metadata": {
            "width": width, "height": height, "fps": fps, "frame_count": frame_count,
        },
        "tracked_frame_window": {"start_frame": start, "end_frame": end},
        "outputs": [
            str(path.relative_to(root)).replace("\\", "/") for path in all_outputs
        ],
        "interpretation_note": (
            "Pose-derived 2D proxies support individual visual review. They do not "
            "measure ground force or certify technique success."
        ),
    }
    manifest.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
    print(f"\nPipeline complete. Manifest: {manifest}")


if __name__ == "__main__":
    main()
