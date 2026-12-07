r"""Create a release-aligned proxy plot and pose-frame comparison sheet.

Copy this file into the project's scripts/ directory, then run:
  .\.venv\Scripts\python.exe .\scripts\plot_release_comparison.py `
    --config .\configs\hip_proxy_comparison.json `
    --output .\data\comparisons\release_aligned_hip_proxy_visuals.png
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision


LANDMARKS = {
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
    "left_foot_index": 31,
    "right_foot_index": 32,
}

BONES = (
    ("foot_index", "ankle"),
    ("shoulder", "elbow"),
    ("elbow", "wrist"),
    ("shoulder", "hip"),
    ("hip", "knee"),
    ("knee", "ankle"),
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def to_pixel(row: dict[str, str], name: str, width: int, height: int):
    return int(float(row[f"{name}_x"]) * width), int(float(row[f"{name}_y"]) * height)


def midpoint(first, second):
    return ((first[0] + second[0]) // 2, (first[1] + second[1]) // 2)


def draw_sequence_number(frame, point, number: int, color) -> None:
    if point is None:
        return
    height, width = frame.shape[:2]
    x = min(max(point[0], 16), width - 16)
    y = min(max(point[1] - 18, 16), height - 16)
    cv2.circle(frame, (x, y), 14, (25, 25, 25), -1, cv2.LINE_AA)
    cv2.circle(frame, (x, y), 14, color, 2, cv2.LINE_AA)
    label = str(number)
    text_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)[0]
    origin = (x - text_size[0] // 2, y + text_size[1] // 2)
    cv2.putText(
        frame, label, origin, cv2.FONT_HERSHEY_SIMPLEX,
        0.55, (255, 255, 255), 2, cv2.LINE_AA,
    )


def draw_support_marker(frame, point, shape: str, color) -> None:
    """Draw a non-numbered marker for a support/block-side landmark."""
    if point is None:
        return
    x, y = point
    radius = 11
    if shape == "square":
        cv2.rectangle(
            frame, (x - radius, y - radius), (x + radius, y + radius),
            color, 3, cv2.LINE_AA,
        )
    elif shape == "diamond":
        top, right, bottom, left = (
            (x, y - radius), (x + radius, y),
            (x, y + radius), (x - radius, y),
        )
        for first, second in ((top, right), (right, bottom), (bottom, left), (left, top)):
            cv2.line(frame, first, second, color, 3, cv2.LINE_AA)
    elif shape == "triangle":
        top = (x, y - radius)
        lower_right = (x + radius, y + radius)
        lower_left = (x - radius, y + radius)
        for first, second in ((top, lower_right), (lower_right, lower_left), (lower_left, top)):
            cv2.line(frame, first, second, color, 3, cv2.LINE_AA)


def draw_pose(
    frame,
    row: dict[str, str],
    throwing_hand: str,
    excluded_landmarks: set[str],
    is_release_frame: bool = False,
) -> None:
    height, width = frame.shape[:2]
    throw_side = throwing_hand.lower()
    block_side = "left" if throw_side == "right" else "right"
    colors = {
        throw_side: (255, 0, 255),  # magenta: throwing side
        block_side: (255, 255, 0),  # cyan: block side
    }
    points = {}
    for name in LANDMARKS:
        if name in excluded_landmarks:
            points[name] = None
            continue
        try:
            visible = float(row[f"{name}_visibility"]) >= 0.5
            points[name] = to_pixel(row, name, width, height) if visible else None
        except (KeyError, ValueError):
            points[name] = None

    for side in ("left", "right"):
        for proximal, distal in BONES:
            first = points.get(f"{side}_{proximal}")
            second = points.get(f"{side}_{distal}")
            if first is not None and second is not None:
                cv2.line(frame, first, second, colors[side], 4, cv2.LINE_AA)

    # These pair lines are projected image-plane axes, not 3D rotation axes.
    for first_name, second_name in (
        ("left_shoulder", "right_shoulder"),
        ("left_hip", "right_hip"),
    ):
        first, second = points[first_name], points[second_name]
        if first is not None and second is not None:
            cv2.line(frame, first, second, (0, 200, 255), 3, cv2.LINE_AA)

    for point in points.values():
        if point is not None:
            cv2.circle(frame, point, 6, (0, 0, 255), -1, cv2.LINE_AA)

    # This is the athlete's proposed kinetic-chain order, not a model prediction.
    throw_shoulder = points.get(f"{throw_side}_shoulder")
    throw_hip = points.get(f"{throw_side}_hip")
    shoulder_pair = (points.get("left_shoulder"), points.get("right_shoulder"))
    chest_center = (
        midpoint(*shoulder_pair)
        if shoulder_pair[0] is not None and shoulder_pair[1] is not None
        else None
    )
    oblique_proxy = (
        midpoint(throw_hip, throw_shoulder)
        if throw_hip is not None and throw_shoulder is not None
        else None
    )
    sequence_points = (
        points.get(f"{throw_side}_foot_index"),
        points.get(f"{throw_side}_ankle"),
        points.get(f"{throw_side}_knee"),
        throw_hip,
        oblique_proxy,
        chest_center,
        throw_shoulder,
        points.get(f"{throw_side}_elbow"),
        points.get(f"{throw_side}_wrist"),
    )
    for number, point in enumerate(sequence_points, start=1):
        draw_sequence_number(frame, point, number, colors[throw_side])

    # Different shapes identify the support/block-side contribution.
    # The absent athlete_001 elbow and wrist are masked by config, so no
    # support-arm markers are drawn for those missing landmarks.
    support_color = colors[block_side]
    draw_support_marker(
        frame, points.get(f"{block_side}_shoulder"), "square", support_color
    )
    for name in ("hip", "knee", "ankle", "foot_index"):
        draw_support_marker(
            frame, points.get(f"{block_side}_{name}"), "diamond", support_color
        )
    for name in ("elbow", "wrist"):
        draw_support_marker(
            frame, points.get(f"{block_side}_{name}"), "triangle", support_color
        )

    if is_release_frame:
        cv2.putText(
            frame,
            "10 RELEASE (ANNOTATED)",
            (12, 34),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )

    shoulder = points.get(f"{throw_side}_shoulder")
    if shoulder is not None:
        label = f"{throw_side.upper()} THROW"
        text_x = min(max(8, shoulder[0] + 10), max(8, width - 150))
        text_y = min(max(24, shoulder[1] - 10), height - 8)
        cv2.putText(
            frame,
            label,
            (text_x, text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            colors[throw_side],
            2,
            cv2.LINE_AA,
        )


def nearest_pose_csv(processed_dir: Path, wanted_frames: set[int]):
    candidates = []
    for pose_path in sorted(processed_dir.glob("*_pose_window_*.csv")):
        rows = read_csv(pose_path)
        by_frame = {int(row["frame_index"]): row for row in rows}
        if wanted_frames.issubset(by_frame):
            candidates.append((len(by_frame), pose_path, by_frame))
    if not candidates:
        raise FileNotFoundError(
            f"No pose-window CSV in {processed_dir} covers frames "
            f"{sorted(wanted_frames)}"
        )
    return max(candidates, key=lambda item: item[0])


def detect_foot_points(frame, landmarker) -> dict[str, str]:
    """Run pose inference on this snapshot to add foot-index/toe-area points."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect(image)
    if not result.pose_landmarks:
        return {}
    pose = result.pose_landmarks[0]
    names_by_index = {31: "left_foot_index", 32: "right_foot_index"}
    values = {}
    for index, name in names_by_index.items():
        point = pose[index]
        values[f"{name}_x"] = str(point.x)
        values[f"{name}_y"] = str(point.y)
        values[f"{name}_visibility"] = str(point.visibility)
    return values


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Plot release-aligned proxy data and pose snapshots."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--offsets",
        type=float,
        nargs="+",
        default=[-0.5, -0.25, 0.0, 0.2],
        help="Snapshot times in seconds relative to release.",
    )
    args = parser.parse_args()

    config_path = args.config.resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"Config not found: {config_path}")
    project_root = config_path.parent.parent
    output_path = args.output
    if not output_path.is_absolute():
        output_path = project_root / output_path
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"Output exists; choose a new filename: {output_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    before = float(config["window_before_seconds"])
    after = float(config["window_after_seconds"])
    model_path = project_root / "models" / "pose_landmarker_lite.task"
    if not model_path.is_file():
        raise FileNotFoundError(f"Pose model not found: {model_path}")
    options = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.IMAGE,
        num_poses=1,
    )
    landmarker = vision.PoseLandmarker.create_from_options(options)
    if any(offset < -before or offset > after for offset in args.offsets):
        raise ValueError("Snapshot offsets must fit the configured release window.")

    athletes = []
    for athlete in config["athletes"]:
        proxy_path = Path(athlete["hip_proxy_csv"])
        if not proxy_path.is_absolute():
            proxy_path = project_root / proxy_path
        proxy_path = proxy_path.resolve()
        if not proxy_path.is_file():
            raise FileNotFoundError(f"Hip-proxy CSV not found: {proxy_path}")

        attempt_dir = proxy_path.parent.parent
        attempt_name = proxy_path.name.split("_hip_proxy_")[0]
        video_path = attempt_dir / "raw" / f"{attempt_name}.mp4"
        if not video_path.is_file():
            raise FileNotFoundError(f"Video not found: {video_path}")

        proxy_rows = [
            row
            for row in read_csv(proxy_path)
            if row.get("angle_usable", "").lower() == "true"
        ]
        release_frame = int(athlete["release_frame"])
        release_rows = [
            row for row in proxy_rows if int(row["frame_index"]) == release_frame
        ]
        if not release_rows:
            raise ValueError(
                f"{athlete['athlete_id']}: usable release frame {release_frame} "
                "was not found in the hip-proxy CSV."
            )
        release_time = float(release_rows[0]["timestamp_seconds"])

        capture = cv2.VideoCapture(str(video_path))
        try:
            if not capture.isOpened():
                raise ValueError(f"Could not open video: {video_path}")
            fps = float(capture.get(cv2.CAP_PROP_FPS))
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if fps <= 0:
                raise ValueError(f"FPS unavailable: {video_path}")

            wanted_frames = {
                release_frame + round(offset * fps) for offset in args.offsets
            }
            _, _, pose_by_frame = nearest_pose_csv(proxy_path.parent, wanted_frames)
            snapshots = []
            for offset in args.offsets:
                frame_index = release_frame + round(offset * fps)
                if not 0 <= frame_index < frame_count:
                    raise ValueError(
                        f"{athlete['athlete_id']}: frame {frame_index} is outside video."
                    )
                capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                success, frame = capture.read()
                if not success:
                    raise ValueError(f"Could not read frame {frame_index} from video.")
                pose_row = pose_by_frame[frame_index]
                if pose_row.get("pose_detected", "").lower() != "true":
                    raise ValueError(
                        f"{athlete['athlete_id']}: no pose detected at frame {frame_index}."
                    )
                pose_row.update(detect_foot_points(frame, landmarker))
                draw_pose(
                    frame,
                    pose_row,
                    str(athlete["throwing_hand"]),
                    set(athlete.get("exclude_landmarks", [])),
                    is_release_frame=(frame_index == release_frame),
                )
                actual_offset = (frame_index - release_frame) / fps
                snapshots.append((actual_offset, frame_index, frame))
        finally:
            capture.release()

        window_rows = []
        for row in proxy_rows:
            relative_time = float(row["timestamp_seconds"]) - release_time
            if -before <= relative_time <= after:
                signed_difference = float(
                    row["shoulder_vs_pelvis_axis_angle_deg"]
                )
                separation = abs(signed_difference)
                window_rows.append((relative_time, separation))
        if not window_rows:
            raise ValueError(f"No usable release-window rows for {athlete['athlete_id']}.")
        athletes.append(
            {
                **athlete,
                "window_rows": sorted(window_rows),
                "snapshots": snapshots,
            }
        )

    if len(athletes) != 2:
        raise ValueError("This comparison figure expects exactly two athletes.")

    landmarker.close()
    fig = plt.figure(figsize=(18, 14), constrained_layout=True)
    grid = fig.add_gridspec(3, 4, height_ratios=(1.15, 1.8, 1.8))
    fig.suptitle(
        "Shot-put release comparison: proxy trend and pose snapshots", fontsize=17
    )

    for index, athlete in enumerate(athletes):
        ax = fig.add_subplot(grid[0, index * 2 : (index + 1) * 2])
        times = [item[0] for item in athlete["window_rows"]]
        values = [item[1] for item in athlete["window_rows"]]
        ax.plot(times, values, marker="o", markersize=4, linewidth=1.5)
        ax.axvline(0, color="red", linestyle="--", label="Annotated release")
        ax.set_title(
            f"{athlete['athlete_id']} — {athlete['throwing_hand']} hand"
            + (
                f"\n{athlete['limb_note']}"
                if athlete.get("limb_note")
                else ""
            )
        )
        ax.set_xlim(-before, after)
        ax.set_ylim(0, 90)
        ax.set_xlabel("Seconds from release")
        ax.set_ylabel("Absolute projected shoulder–pelvis axis difference (°)")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")

    for row_index, athlete in enumerate(athletes, start=1):
        for column, (actual_offset, frame_index, frame) in enumerate(
            athlete["snapshots"]
        ):
            ax = fig.add_subplot(grid[row_index, column])
            ax.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            ax.set_title(f"{actual_offset:+.2f} s | frame {frame_index}", fontsize=10)
            ax.axis("off")
        fig.text(
            0.01,
            0.67 if row_index == 1 else 0.34,
            f"{athlete['athlete_id']} ({athlete['throwing_hand']})",
            rotation=90,
            va="center",
            ha="left",
            fontsize=11,
        )

    fig.text(
        0.5,
        0.023,
        "Working throwing-side sequence: 1 foot/toe-area proxy → 2 ankle → "
        "3 knee → 4 hip → 5 oblique proxy → 6 chest proxy → 7 shoulder → "
        "8 elbow → 9 wrist → 10 annotated release",
        ha="center",
        fontsize=10,
    )
    fig.text(
        0.5,
        0.005,
        "Numbered magenta circles = throwing chain; cyan square = support shoulder, "
        "diamond = support lower body, triangle = support arm if present. "
        "Foot index is a toe-area proxy; 5 and 6 are geometric proxies. "
        "10 is the annotated release, not a detected shot location.",
        ha="center",
        fontsize=9,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(f"Comparison visualization saved to {output_path}")


if __name__ == "__main__":
    main()
