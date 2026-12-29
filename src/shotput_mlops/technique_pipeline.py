"""Review-only evidence pipeline for explicitly selected non-standing protocols."""

from __future__ import annotations

import math
import re
from dataclasses import asdict
from types import MappingProxyType
from typing import Any, Mapping

from shotput_mlops.technique_events import (
    CameraEvidence,
    EventFrameRange,
    HoldingBarMetadata,
    LandmarkEvidence,
    PhaseCoverage,
    SeatedSetup,
    TechniqueEventEvidence,
)
from shotput_mlops.techniques import select_protocol

PIPELINE_VERSION = "1.1"

# Starter annotation vocabularies only; they are not validated event sequences.
NON_STANDING_PHASE_LABELS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "step_shuffle": (
        "setup", "step_sequence", "delivery", "release", "recovery",
    ),
    "linear_glide": (
        "setup", "unseating", "drive", "glide", "drive_foot_contact",
        "block_foot_contact", "delivery", "release", "recovery",
    ),
    "rotational": (
        "setup", "wind_up", "entry", "single_support", "flight",
        "center_contact", "block_contact", "delivery", "release", "recovery",
    ),
    "seated_put": (
        "stationary_setup", "preparation", "delivery", "release", "landing",
    ),
})

_EVIDENCE_KEYS = {
    "attempt_id", "reviewer_id", "context", "approach", "approach_source",
    "variant", "throwing_hand", "recovery", "camera", "frame_count",
    "visible_phase_coverage", "events", "seated_setup", "holding_bar",
    "landmarks",
}


def _object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a JSON object")
    return value


def _records(value: Any, name: str) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a JSON array")
    return tuple(_object(row, f"{name} item") for row in value)


def _validate_record_keys(
    row: dict[str, Any],
    expected: set[str],
    name: str,
) -> None:
    missing = expected - row.keys()
    extra = row.keys() - expected
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing fields: {', '.join(sorted(missing))}")
        if extra:
            details.append(f"unexpected fields: {', '.join(sorted(extra))}")
        raise ValueError(f"Invalid {name} ({'; '.join(details)})")


def _optional_record(value: Any, name: str) -> dict[str, Any] | None:
    if value is None:
        return None
    return _object(value, name)


def _parse_evidence(payload: Any) -> TechniqueEventEvidence:
    row = _object(payload, "evidence")
    missing = _EVIDENCE_KEYS - row.keys()
    extra = row.keys() - _EVIDENCE_KEYS
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing fields: {', '.join(sorted(missing))}")
        if extra:
            details.append(f"unexpected fields: {', '.join(sorted(extra))}")
        raise ValueError(f"Invalid evidence record ({'; '.join(details)})")

    camera = _object(row["camera"], "evidence.camera")
    if set(camera) != {"camera_id", "view", "fps"}:
        raise ValueError("evidence.camera must contain camera_id, view, and fps")
    for field in ("camera_id", "view"):
        if not isinstance(camera[field], str):
            raise ValueError(f"evidence.camera.{field} must be a string")
    fps = camera["fps"]
    if fps is not None and (
        isinstance(fps, bool) or not isinstance(fps, (int, float))
        or not math.isfinite(fps)
    ):
        raise ValueError("evidence.camera.fps must be a finite number or null")

    frame_count = row["frame_count"]
    if type(frame_count) is not int:
        raise ValueError("evidence.frame_count must be an integer")
    for field in (
        "attempt_id", "reviewer_id", "context", "approach", "approach_source",
        "throwing_hand", "recovery",
    ):
        if not isinstance(row[field], str):
            raise ValueError(f"evidence.{field} must be a string")
    if row["variant"] is not None and not isinstance(row["variant"], str):
        raise ValueError("evidence.variant must be a string or null")

    phase_rows = _records(
        row["visible_phase_coverage"],
        "evidence.visible_phase_coverage",
    )
    event_rows = _records(row["events"], "evidence.events")
    landmark_rows = _records(row["landmarks"], "evidence.landmarks")
    for phase in phase_rows:
        _validate_record_keys(
            phase,
            {"phase", "outcome", "frame_start", "frame_end", "note"},
            "phase coverage",
        )
        if any(
            not isinstance(phase[field], str)
            for field in ("phase", "outcome", "note")
        ):
            raise ValueError("phase, outcome, and note must be strings")
        if any(
            phase[field] is not None and type(phase[field]) is not int
            for field in ("frame_start", "frame_end")
        ):
            raise ValueError("phase coverage frame bounds must be integers or null")
    for event in event_rows:
        _validate_record_keys(
            event,
            {
                "order_index", "event_name", "phase", "outcome", "frame_start",
                "frame_end", "confidence", "note",
            },
            "event",
        )
        if type(event["order_index"]) is not int:
            raise ValueError("event order_index must be an integer")
        if any(
            not isinstance(event[field], str)
            for field in ("event_name", "phase", "outcome", "note")
        ):
            raise ValueError("event names, phase, outcome, and note must be strings")
        if any(
            event[field] is not None and type(event[field]) is not int
            for field in ("frame_start", "frame_end")
        ):
            raise ValueError("event frame bounds must be integers or null")
        confidence = event["confidence"]
        if confidence is not None and (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
        ):
            raise ValueError("event confidence must be a finite number or null")
    for landmark in landmark_rows:
        _validate_record_keys(
            landmark,
            {"landmark", "status", "note"},
            "landmark evidence",
        )
        if any(
            not isinstance(landmark[field], str)
            for field in ("landmark", "status", "note")
        ):
            raise ValueError("landmark, status, and note must be strings")

    seated_setup_row = _optional_record(row["seated_setup"], "evidence.seated_setup")
    if seated_setup_row is not None:
        _validate_record_keys(
            seated_setup_row,
            {
                "seat_type", "orientation", "stationary_at_start",
                "seat_contact_through_landing", "note",
            },
            "seated setup evidence",
        )
        if (
            seated_setup_row["seat_type"] is not None
            and not isinstance(seated_setup_row["seat_type"], str)
        ):
            raise ValueError("seated setup seat_type must be a string or null")
        if not isinstance(seated_setup_row["note"], str):
            raise ValueError("seated setup note must be a string")
    holding_bar_row = _optional_record(row["holding_bar"], "evidence.holding_bar")
    if holding_bar_row is not None:
        _validate_record_keys(
            holding_bar_row,
            {"present", "used_for_support", "description", "inspection_reference"},
            "holding-bar evidence",
        )
        for field in ("present", "used_for_support"):
            if (
                holding_bar_row[field] is not None
                and type(holding_bar_row[field]) is not bool
            ):
                raise ValueError(f"holding-bar {field} must be a boolean or null")
        if not isinstance(holding_bar_row["description"], str):
            raise ValueError("holding-bar description must be a string")
        if (
            holding_bar_row["inspection_reference"] is not None
            and not isinstance(holding_bar_row["inspection_reference"], str)
        ):
            raise ValueError("holding-bar inspection_reference must be a string or null")
    try:
        return TechniqueEventEvidence(
            attempt_id=row["attempt_id"],
            reviewer_id=row["reviewer_id"],
            context=row["context"],
            approach=row["approach"],
            approach_source=row["approach_source"],
            variant=row["variant"],
            throwing_hand=row["throwing_hand"],
            recovery=row["recovery"],
            camera=CameraEvidence(**camera),
            frame_count=frame_count,
            visible_phase_coverage=tuple(PhaseCoverage(**item) for item in phase_rows),
            events=tuple(EventFrameRange(**item) for item in event_rows),
            seated_setup=(
                None if seated_setup_row is None else SeatedSetup(**seated_setup_row)
            ),
            holding_bar=(
                None if holding_bar_row is None
                else HoldingBarMetadata(**holding_bar_row)
            ),
            landmarks=tuple(
                LandmarkEvidence(**item)
                for item in landmark_rows
            ),
        )
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid technique event evidence: {error}") from error


def build_technique_review_report(
    config: Any,
    *,
    video_name: str,
    video_sha256: str,
    video_frame_count: int,
    video_fps: float,
    video_width: int,
    video_height: int,
) -> dict[str, Any]:
    """Validate one non-standing attempt and build a review-only report."""
    row = _object(config, "config")
    expected_keys = {
        "schema_version", "attempt_id", "protocol_id", "context",
        "confirmation_provenance", "video_path", "evidence",
    }
    missing = expected_keys - row.keys()
    extra = row.keys() - expected_keys
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing fields: {', '.join(sorted(missing))}")
        if extra:
            details.append(f"unexpected fields: {', '.join(sorted(extra))}")
        raise ValueError(f"Invalid pipeline config ({'; '.join(details)})")
    if type(row["schema_version"]) is not int or row["schema_version"] != 1:
        raise ValueError("Unsupported technique review config schema_version")
    if not isinstance(row["video_path"], str) or not row["video_path"].strip():
        raise ValueError("video_path must be a non-empty project-relative path")
    if not isinstance(video_name, str) or not video_name:
        raise ValueError("video_name cannot be empty")
    if not re.fullmatch(r"[0-9a-f]{64}", video_sha256):
        raise ValueError("video_sha256 must be a lowercase SHA-256 digest")
    if type(video_frame_count) is not int or video_frame_count < 1:
        raise ValueError("video_frame_count must be a positive integer")
    if (
        isinstance(video_fps, bool) or not isinstance(video_fps, (int, float))
        or not math.isfinite(video_fps) or video_fps <= 0
    ):
        raise ValueError("video_fps must be a finite positive number")
    if type(video_width) is not int or video_width < 1:
        raise ValueError("video_width must be a positive integer")
    if type(video_height) is not int or video_height < 1:
        raise ValueError("video_height must be a positive integer")

    try:
        selection = select_protocol(
            row["protocol_id"],
            row["context"],
            row["confirmation_provenance"],
        )
    except (TypeError, ValueError) as error:
        raise ValueError(f"Invalid protocol selection: {error}") from error
    protocol = selection.protocol
    if protocol.family not in NON_STANDING_PHASE_LABELS:
        raise ValueError(
            f"{protocol.id} is not supported by this non-standing review pipeline"
        )

    evidence = _parse_evidence(row["evidence"])
    if evidence.attempt_id != row["attempt_id"]:
        raise ValueError("config attempt_id must match evidence.attempt_id")
    if evidence.context != selection.context:
        raise ValueError("config context must match evidence.context")
    if evidence.approach != protocol.family:
        raise ValueError(
            f"evidence approach {evidence.approach!r} does not match "
            f"protocol family {protocol.family!r}"
        )
    if evidence.approach_source == "unknown":
        raise ValueError("A known non-standing protocol requires reviewed approach evidence")
    if evidence.frame_count != video_frame_count:
        raise ValueError(
            "evidence.frame_count does not match the source video's frame count"
        )
    if protocol.id == "seated_put_with_holding_bar":
        if evidence.holding_bar is None or evidence.holding_bar.present is not True:
            raise ValueError(
                "seated_put_with_holding_bar requires holding_bar.present=true"
            )
    elif protocol.id == "seated_put_without_holding_bar":
        if evidence.holding_bar is None or evidence.holding_bar.present is not False:
            raise ValueError(
                "seated_put_without_holding_bar requires holding_bar.present=false"
            )

    coverage_by_phase = {
        coverage.phase: coverage for coverage in evidence.visible_phase_coverage
    }
    phase_coverage = []
    for phase in NON_STANDING_PHASE_LABELS[protocol.family]:
        coverage = coverage_by_phase.pop(phase, None)
        phase_coverage.append({
            "phase": phase,
            "outcome": "unrecorded" if coverage is None else coverage.outcome,
            "frame_start": None if coverage is None else coverage.frame_start,
            "frame_end": None if coverage is None else coverage.frame_end,
            "note": "" if coverage is None else coverage.note,
        })

    event_intervals = []
    for first, second in zip(evidence.events, evidence.events[1:]):
        item = {
            "from_event": first.event_name, "to_event": second.event_name,
            "from_order_index": first.order_index, "to_order_index": second.order_index,
            "quality_status": "insufficient_evidence", "frame_interval": None,
            "nominal_seconds_interval": None,
        }
        if (first.outcome == second.outcome == "visible"
                and first.frame_end is not None and second.frame_start is not None
                and second.frame_start >= first.frame_end):
            low = second.frame_start - first.frame_end
            high = second.frame_end - first.frame_start
            item.update({"quality_status": "qualified", "frame_interval": [low, high],
                         "nominal_seconds_interval": [low / video_fps, high / video_fps]})
        event_intervals.append(item)

    return {
        "pipeline_version": PIPELINE_VERSION,
        "pipeline_status": "review_only",
        "review_status": "human_review_required",
        "attempt_id": evidence.attempt_id,
        "protocol": {
            "id": protocol.id,
            "label": protocol.display_label,
            "family": protocol.family,
            "context": selection.context,
            "confirmation_provenance": selection.confirmation_provenance,
            "evidence_source": evidence.approach_source,
            "variant_note": evidence.variant,
        },
        "source": {
            "video_name": video_name,
            "sha256": video_sha256,
            "frame_count": video_frame_count,
            "fps": video_fps,
            "width": video_width,
            "height": video_height,
            "camera_id": evidence.camera.camera_id,
            "camera_view": evidence.camera.view,
            "camera_fps_recorded": evidence.camera.fps,
            "camera_fps_metadata_status": (
                "recorded" if evidence.camera.fps is not None else "not_recorded"
            ),
        },
        "suggested_phase_labels": list(NON_STANDING_PHASE_LABELS[protocol.family]),
        "phase_coverage": phase_coverage,
        "additional_annotated_phases": [
            asdict(coverage) for coverage in coverage_by_phase.values()
        ],
        "human_reviewed_events": [asdict(event) for event in evidence.events],
        "reviewed_timing": {
            "method": "bounds_between_consecutive_reviewer_marked_event_ranges",
            "status": "qualified" if any(i["quality_status"] == "qualified" for i in event_intervals)
                      else "insufficient_evidence",
            "nominal_fps": video_fps,
            "limitations": "Timing uses nominal video FPS and reviewer ranges; variable frame timing is not verified. This is not a technique score or automatic event detection.",
            "intervals": event_intervals,
        },
        "seated_setup": (
            None if evidence.seated_setup is None else asdict(evidence.seated_setup)
        ),
        "holding_bar": (
            None if evidence.holding_bar is None else asdict(evidence.holding_bar)
        ),
        "landmark_evidence": [asdict(item) for item in evidence.landmarks],
        "limitations": [
            "This pipeline validates and packages human-reviewed evidence only.",
            "Suggested phase labels are not a validated or mandatory event sequence.",
            "No technique-quality score or technique-specific kinematics are generated.",
            "The output is not an official rules or competition adjudication.",
        ],
    }


__all__ = [
    "NON_STANDING_PHASE_LABELS",
    "PIPELINE_VERSION",
    "build_technique_review_report",
]
