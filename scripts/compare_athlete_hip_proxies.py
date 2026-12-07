import argparse
import csv
import json
from pathlib import Path

OUTPUT_FIELDS=[
    "athlete_id",
    "throwing_hand",
    "release_frame",
    "frame_index",
    "timestamp_seconds",
    "seconds_from_release",
    "pelvis_axis_angle_deg",
    "shoulder_axis_angle_deg",
    "shoulder_vs_pelvis_axis_angle_deg",
    "abs_projected_axis_difference_deg",
    "hip_span_px",
    "shoulder_span_px",
    "hip_to_shoulder_ratio",
    "angle_usable",
    "angle_quality",
]

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare athletes hip proxies relative to release."
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="JSON config containing athlete inputs and release annotations",

    )
    return parser.parse_args()

def resolve_path(value: str, project_root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return project_root / path

def validate_throw_protocols(athletes: list[dict[str, object]]) -> None:
    supported_protocols = {"standing_power_position", "glide", "rotational"}
    protocols = []
    for athlete in athletes:
        athlete_id = str(athlete.get("athlete_id", "unknown"))
        protocol = str(athlete.get("throw_protocol", "")).strip()
        if protocol not in supported_protocols:
            raise ValueError(
                f"{athlete_id}: throw_protocol must be one of "
                f"{', '.join(sorted(supported_protocols))}"
            )
        protocols.append(protocol)
    if len(set(protocols)) != 1:
        raise ValueError(
            "Comparisons require matching throw_protocol values; "
            "do not mix standing_power_position, glide, or rotational attempts."
        )

def load_athlete_window(
        athlete: dict[str, object],
        project_root: Path,
        before_seconds: float,
        after_seconds: float,
) -> list[dict[str, str]]:
    athlete_id = str(athlete["athlete_id"])
    throwing_hand = str(athlete["throwing_hand"])
    release_frame = int(athlete["release_frame"])

    input_path = resolve_path(str(athlete["hip_proxy_csv"]), project_root)
    if throwing_hand not in ("right", "left"):
        raise ValueError(f"{athlete_id}: throwing_hand must be 'right' or 'left'")
    if not input_path.is_file():
        raise ValueError(f"{athlete_id} CSV file not found: {input_path}")
    with input_path.open("r", newline="",encoding="utf-8") as input_file:
        rows = list(csv.DictReader(input_file))
    release_rows = [
        row for row in rows
        if int(row["frame_index"]) == release_frame
    ]
    if not release_rows:
        raise ValueError(
            f"{athlete_id}: release frame {release_frame}"
            "does not appear in csv."
        )

    release_row = release_rows[0]
    if release_row.get("angle_usable", "").lower() != "true":
        raise ValueError(
            f"{athlete_id}: release frame {release_frame}"
            "is flagged as unusable in the hip- proxy CSV."
        )

    release_time = float(release_row["timestamp_seconds"])
    selected_rows = []

    for row in rows:
        if row.get("angle_usable", "").lower() != "true":
            continue

        timestamp = float(row["timestamp_seconds"])
        seconds_from_release = timestamp - release_time

        if seconds_from_release < -before_seconds:
            continue
        if seconds_from_release > after_seconds:
            continue

        signed_difference = float(
            row["shoulder_vs_pelvis_axis_angle_deg"]
        )

        selected_rows.append(
            {
                "athlete_id": athlete_id,
                "throwing_hand": throwing_hand,
                "release_frame": str(release_frame),
                "frame_index": row["frame_index"],
                "timestamp_seconds": row["timestamp_seconds"],
                "seconds_from_release": f"{seconds_from_release:.3f}",
                "pelvis_axis_angle_deg": row["pelvis_axis_angle_deg"],
                "shoulder_axis_angle_deg": row["shoulder_axis_angle_deg"],
                "shoulder_vs_pelvis_axis_angle_deg": (
                    f"{signed_difference:.2f}"
                ),
                "abs_projected_axis_difference_deg": (
                    f"{abs(signed_difference):.2f}"
                ),
                "hip_span_px": row["hip_span_px"],
                "shoulder_span_px": row["shoulder_span_px"],
                "hip_to_shoulder_ratio": row["hip_to_shoulder_ratio"],
                "angle_usable": row["angle_usable"],
                "angle_quality": row["angle_quality"],
            }
        )
    if not selected_rows:
        raise ValueError(
            f"{athlete_id}: no usable rows in the configured release window"
        )

    return selected_rows

def main() -> None:
    args = parse_args()
    config_path = args.config.resolve()

    if not config_path.is_file():
        raise FileNotFoundError(f"Config not found: {config_path}")

    project_root = config_path.parent.parent
    config =json.loads(config_path.read_text(encoding="utf-8"))

    before_seconds = float(config["window_before_seconds"])
    after_seconds = float(config["window_after_seconds"])
    athletes = config["athletes"]

    if before_seconds < 0 or after_seconds < 0:
        raise ValueError("Release-window durations cannot be negative.")
    if not isinstance(athletes, list) or len(athletes) < 2:
        raise ValueError("Config must contain at least 2 athletes. ")
    validate_throw_protocols(athletes)
    output_path = resolve_path(str(config["output_csv"]), project_root)

    if output_path.exists():
        raise FileExistsError(
            f"Output already exists; choose anew path in the  config:"
            f"{output_path}"
        )
    combined_rows = []

    for athlete in athletes:
        combined_rows.extend(
            load_athlete_window(
                athlete,
                project_root,
                before_seconds,
                after_seconds,
            )
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w",newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames= OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(combined_rows)

    print(f"Compared {len(athletes)} athletes.")
    print(f"Included {len(combined_rows)} usable release-window rows.")
    print(f"Comparison CSV saved to {output_path}")

if __name__ == "__main__":
    main()
