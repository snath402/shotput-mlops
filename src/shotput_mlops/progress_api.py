"""Read-only local API for the project progress dashboard."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import mimetypes
import os
import re
import sqlite3
import subprocess
import sys
import uuid
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import cv2
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from shotput_mlops.auth import AuthStore, User
from shotput_mlops.competition_profile import CompetitionProfile
from shotput_mlops.techniques import TECHNIQUE_PROTOCOLS, select_protocol
from shotput_mlops.workflow_store import WorkflowStore
from shotput_mlops.rule_review import contract_payload

from shotput_mlops.multiview import (
    CAMERA_VIEWS,
    normalize_camera_view,
    release_event_quality,
    single_view_quality,
    validate_camera_view_record,
)


ASSET_SUFFIXES = {
    "knee_angles": "_knee_angles_release_aligned.png",
    "kinetic_chain_signals": "_kinetic_chain_individual_review_v2.png",
    "landmark_frames": "_kinetic_chain_frames_individual.png",
}
SIGNAL_LABELS = {
    "throw_knee_angle_deg": "Throwing-side knee angle (2D projection)",
    "support_knee_angle_deg": "Block-side knee angle (2D projection)",
    "throw_foot_speed_torso_lengths_s": "Throwing foot image speed",
    "support_foot_speed_torso_lengths_s": "Block-side foot image speed",
    "pelvis_axis_angle_deg": "Pelvis-axis angle (2D projection)",
    "shoulder_pelvis_separation_signed_deg": (
        "Shoulder–pelvis axis separation (2D projection, signed)"
    ),
    "throw_elbow_angle_deg": "Throwing elbow angle (2D projection)",
    "throw_wrist_speed_torso_lengths_s": "Throwing wrist image speed",
    "support_elbow_angle_deg": "Block-side elbow angle (2D projection)",
    "support_shoulder_speed_torso_lengths_s": "Block-side shoulder image speed",
}
SIGNAL_UNITS = {
    "throw_knee_angle_deg": "degrees",
    "support_knee_angle_deg": "degrees",
    "throw_foot_speed_torso_lengths_s": "torso lengths/s (s⁻¹)",
    "support_foot_speed_torso_lengths_s": "torso lengths/s (s⁻¹)",
    "pelvis_axis_angle_deg": "degrees",
    "shoulder_pelvis_separation_signed_deg": "degrees",
    "throw_elbow_angle_deg": "degrees",
    "throw_wrist_speed_torso_lengths_s": "torso lengths/s (s⁻¹)",
    "support_elbow_angle_deg": "degrees",
    "support_shoulder_speed_torso_lengths_s": "torso lengths/s (s⁻¹)",
}
KNEE_FIELDS = ("throw_knee_angle_deg", "support_knee_angle_deg")
SEPARATION_FIELD = "shoulder_pelvis_separation_signed_deg"
SEPARATION_ABS_FIELD = "shoulder_pelvis_separation_abs_deg"
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
THROW_STYLE_TECHNIQUES = {
    protocol.id: protocol.id
    for protocol in TECHNIQUE_PROTOCOLS
}
THROW_STYLE_TECHNIQUES.update({
    "standing": "standing_power_position",
    "half_spin": "unknown_unconfirmed",
    "rotational": "unknown_unconfirmed",
    "other": "unknown_unconfirmed",
})


def measurement_capabilities(
    camera_view: str | None,
    camera_view_source: str | None = None,
    excluded_signals: dict[str, str] | None = None,
    release_quality: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Describe dashboard signal availability separately from view quality."""
    excluded_signals = excluded_signals or {}
    measurements = []
    for field, label in SIGNAL_LABELS.items():
        quality = single_view_quality(
            field,
            camera_view,
            excluded_signals.get(field),
            camera_view_source=camera_view_source,
        )
        excluded = field in excluded_signals
        measurements.append({
            "field": field,
            "label": label,
            "unit": SIGNAL_UNITS[field],
            "measurement_type": (
                "2d_projection" if field.endswith("_deg")
                else "normalized_image_motion"
            ),
            "availability_status": "unavailable" if excluded else "available",
            "availability_reason": (
                "This signal is suppressed by the review-profile exclusion."
                if excluded else
                "The single-view pipeline can produce this raw image-space signal "
                "when its pose samples are present; this does not establish "
                "anatomical or 3D validity."
            ),
            "quality_status": quality["status"],
            "quality_reason": quality["reason"],
        })
    if release_quality is not None:
        release_available = release_quality["status"] == "available"
        measurements.append({
            "field": "release_frame",
            "label": "Human-confirmed release event",
            "unit": "frame",
            "measurement_type": "event",
            "availability_status": (
                "available" if release_available else "unavailable"
            ),
            "availability_reason": release_quality["reason"],
            "quality_status": release_quality["status"],
            "quality_reason": release_quality["reason"],
        })
    return {
        "camera_view": camera_view,
        "camera_view_source": camera_view_source,
        "camera_view_category": normalize_camera_view(camera_view),
        "measurements": measurements,
    }


class ProjectProgress:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _read_csv(self, relative_path: str) -> list[dict[str, str]]:
        path = self.root / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"Progress data file not found: {path}")
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as source:
                return list(csv.DictReader(source))
        except UnicodeDecodeError:
            with path.open("r", newline="", encoding="cp1252") as source:
                return list(csv.DictReader(source))

    def progress_log(self) -> list[dict[str, str]]:
        rows = self._read_csv("docs/project_progress_log.csv")
        fields = (
            "entry_id", "date_or_period", "phase", "task", "what_was_done",
            "status", "next_action",
        )
        return [{field: row.get(field, "") for field in fields} for row in rows]

    def backlog(self) -> list[dict[str, str]]:
        rows = self._read_csv("docs/jira_backlog_import.csv")
        fields = ("Issue Type", "Summary", "Description", "Priority", "Status", "Labels")
        return [{field: row.get(field, "") for field in fields} for row in rows]

    @staticmethod
    def _read_rows(path: Path) -> list[dict[str, str]]:
        if not path.is_file():
            return []
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as source:
                return list(csv.DictReader(source))
        except UnicodeDecodeError:
            with path.open("r", newline="", encoding="cp1252") as source:
                return list(csv.DictReader(source))

    @staticmethod
    def _manifest_for(processed: Path, stem: str) -> tuple[Path | None, dict[str, Any]]:
        direct = processed / f"{stem}_pipeline_manifest.json"
        manifests = [direct] if direct.is_file() else []
        manifests.extend(
            path for path in sorted(processed.glob("*_pipeline_manifest.json"))
            if path != direct
        )
        for path in manifests:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            video_stem = Path(str(manifest.get("video", ""))).stem
            if path == direct or video_stem == stem:
                return path, manifest
        return None, {}

    @staticmethod
    def _release_from_signals(path: Path) -> int | None:
        rows = ProjectProgress._read_rows(path)
        for row in rows:
            try:
                return int(row["release_frame"])
            except (KeyError, TypeError, ValueError):
                continue
        return None

    @staticmethod
    def _read_review_profile(path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {
                "camera_view": None,
                "camera_view_source": None,
                "camera_view_category": "unknown",
                "excluded_signals": {},
            }
        profile = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(profile, dict):
            raise ValueError(f"Invalid review profile: {path}")
        camera_view = profile.get("camera_view")
        if camera_view is not None and (
            not isinstance(camera_view, str) or not camera_view.strip()
        ):
            raise ValueError(f"Invalid camera_view in review profile: {path}")
        camera_view_source = profile.get("camera_view_source")
        if camera_view_source is not None and (
            not isinstance(camera_view_source, str)
            or camera_view_source not in {
                "human_confirmed", "visual_estimate", "unknown",
            }
        ):
            raise ValueError(f"Invalid camera_view_source in review profile: {path}")
        exclusions = profile.get("excluded_signals", {})
        if not isinstance(exclusions, dict) or any(
            not isinstance(field, str) or not isinstance(reason, str)
            or not reason.strip() or field not in SIGNAL_LABELS
            for field, reason in exclusions.items()
        ):
            raise ValueError(f"Invalid excluded_signals in review profile: {path}")
        return {
            "camera_view": camera_view,
            "camera_view_source": camera_view_source,
            "camera_view_category": normalize_camera_view(camera_view),
            "excluded_signals": exclusions,
        }

    @staticmethod
    def _read_annotation_camera_metadata(path: Path) -> dict[str, str | None]:
        if not path.is_file():
            return {"camera_view": None, "camera_view_source": None}
        config = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError(f"Invalid attempt annotation config: {path}")
        camera_view = config.get("camera_view")
        if camera_view is not None and (
            not isinstance(camera_view, str) or not camera_view.strip()
        ):
            raise ValueError(f"Invalid camera_view in attempt annotation config: {path}")
        camera_view_source = config.get("camera_view_source")
        if camera_view_source is not None and (
            not isinstance(camera_view_source, str)
            or camera_view_source not in {
                "human_confirmed", "visual_estimate", "unknown",
            }
        ):
            raise ValueError(
                f"Invalid camera_view_source in attempt annotation config: {path}"
            )
        return {
            "camera_view": camera_view,
            "camera_view_source": camera_view_source,
        }

    @staticmethod
    def _read_throw_style(path: Path) -> str | None:
        if not path.is_file():
            return None
        config = json.loads(path.read_text(encoding="utf-8"))
        style = config.get("throw_style") if isinstance(config, dict) else None
        return style if isinstance(style, str) else None

    def _hip_proxy_path(
        self, processed: Path, stem: str, manifest: dict[str, Any],
    ) -> Path | None:
        outputs = manifest.get("outputs")
        if isinstance(outputs, list):
            for output in outputs:
                if not isinstance(output, str):
                    continue
                relative = Path(output)
                if (
                    relative.name.startswith(f"{stem}_hip_proxy_")
                    and relative.suffix.lower() == ".csv"
                ):
                    candidate = (self.root / relative).resolve()
                    try:
                        candidate.relative_to(processed.resolve())
                    except ValueError as exc:
                        raise ValueError(
                            f"Manifest hip-proxy output is outside the attempt: {output}"
                        ) from exc
                    return candidate

        window = manifest.get("tracked_frame_window")
        if isinstance(window, dict):
            try:
                start = int(window["start_frame"])
                end = int(window["end_frame"])
            except (KeyError, TypeError, ValueError):
                return None
            return processed / f"{stem}_hip_proxy_{start:05d}_{end:05d}.csv"

        if "outputs" in manifest:
            return None

        legacy_candidates = sorted(
            processed.glob(f"{stem}_hip_proxy*.csv"),
            key=lambda path: ("quality" not in path.name.lower(), path.name),
        )
        return legacy_candidates[0] if legacy_candidates else None

    def attempts(self) -> list[dict[str, Any]]:
        athletes_root = self.root / "data" / "athletes"
        if not athletes_root.is_dir():
            return []

        attempts: list[dict[str, Any]] = []
        for processed in sorted(athletes_root.glob("athlete_*/*/*/processed")):
            if not processed.is_dir():
                continue
            athlete_id, session_id, technique = processed.parts[-4:-1]
            candidates: set[str] = set()
            for report in sorted(processed.glob("*_athlete_review.html")):
                candidates.add(report.name.removesuffix("_athlete_review.html"))
            for manifest_path in sorted(processed.glob("*_pipeline_manifest.json")):
                candidates.add(manifest_path.name.removesuffix("_pipeline_manifest.json"))

            for stem in sorted(candidates):
                report_path = processed / f"{stem}_athlete_review.html"
                report_available = report_path.is_file()
                manifest_path, manifest = self._manifest_for(processed, stem)
                signals_path = processed / f"{stem}_kinetic_chain_signals_v3.csv"
                release_frame = manifest.get("release_frame")
                release_source = "pipeline manifest" if release_frame is not None else None
                if release_frame is None:
                    release_frame = self._release_from_signals(signals_path)
                    if release_frame is not None:
                        release_source = "kinetic-chain signal CSV"
                csv_release_frame = self._release_from_signals(signals_path)
                release_quality = release_event_quality(
                    manifest.get("release_frame"), csv_release_frame
                )
                throw_style = self._read_throw_style(
                    processed.parent / "annotations" / f"{stem}.json"
                )
                technique_supported = throw_style in (None, "standing")

                attempt_id = str(manifest.get("attempt_id") or stem)
                assets = {
                    asset: (processed / f"{stem}{suffix}").is_file()
                    for asset, suffix in ASSET_SUFFIXES.items()
                }
                complete = bool(report_available and all(assets.values()))
                attempts.append({
                    "athlete_id": athlete_id,
                    "session_id": session_id,
                    "technique": technique,
                    "attempt_id": attempt_id,
                    "artifact_stem": stem,
                    "status": "complete" if complete else "incomplete",
                    "manifest_available": manifest_path is not None,
                    "manifest_status": (
                        "available" if manifest_path is not None
                        else "legacy run (no manifest)"
                    ),
                    "release_frame": release_frame,
                    "release_frame_source": release_source,
                    "release_frame_quality": release_quality,
                    "throw_style": throw_style,
                    "technique_supported": technique_supported,
                    "assets": assets,
                })
        return attempts

    def attempt_insights(
        self, athlete_id: str, session_id: str, technique: str, attempt_id: str,
    ) -> dict[str, Any]:
        attempt = next(
            (
                item for item in self.attempts()
                if item["athlete_id"] == athlete_id
                and item["session_id"] == session_id
                and item["technique"] == technique
                and item["attempt_id"] == attempt_id
            ),
            None,
        )
        if attempt is None:
            raise HTTPException(status_code=404, detail="Attempt not found")

        annotation_root = self.root / "data" / "annotations"
        event_rows = self._read_rows(annotation_root / "phase_event_review.csv")
        audit_rows = self._read_rows(annotation_root / "pose_reliability_audit.csv")
        video_stem = attempt["artifact_stem"]

        def belongs_to_attempt(row: dict[str, str]) -> bool:
            return (
                row.get("athlete_id") == athlete_id
                and row.get("session_id", "session_001") == session_id
                and Path(row.get("video_path", "")).stem == video_stem
            )

        events: list[dict[str, Any]] = []
        frame_count: int | None = None
        for row in event_rows:
            if not belongs_to_attempt(row):
                continue
            try:
                start = int(row["candidate_start_frame"]) if row.get(
                    "candidate_start_frame"
                ) else None
                end = int(row["candidate_end_frame"]) if row.get(
                    "candidate_end_frame"
                ) else None
                confidence = float(row["confidence"]) if row.get("confidence") else None
                current_frame_count = int(row["frame_count"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid phase-event annotation for {video_stem}: {row}"
                ) from exc
            if current_frame_count <= 0 or (
                start is not None and not 0 <= start < current_frame_count
            ) or (
                end is not None and not 0 <= end < current_frame_count
            ) or (
                start is not None and end is not None and start > end
            ):
                raise ValueError(
                    f"Out-of-range phase-event annotation for {video_stem}: {row}"
                )
            frame_count = current_frame_count
            events.append({
                "event_name": row.get("event_name", ""),
                "outcome": row.get("outcome", ""),
                "candidate_start_frame": start,
                "candidate_end_frame": end,
                "confidence": confidence,
                "source": row.get("source", ""),
                "review_status": row.get("review_status", ""),
                "visibility": row.get("visibility", ""),
                "note": row.get("note", ""),
            })

        reliability = [
            {
                "signal": row.get("signal", ""),
                "camera_view": row.get("camera_view", ""),
                "camera_view_status": row.get("camera_view_status", ""),
                "analysis_window": row.get("analysis_window", ""),
                "visibility_evidence": row.get("visibility_evidence", ""),
                "availability": row.get("availability", ""),
                "usability": row.get("usability", ""),
                "reason_or_note": row.get("reason_or_note", ""),
            }
            for row in audit_rows if belongs_to_attempt(row)
        ]
        return {
            "attempt_id": attempt_id,
            "artifact_stem": video_stem,
            "available": bool(events or reliability),
            "frame_count": frame_count,
            "events": events,
            "reliability": reliability,
        }

    def attempt_advanced_outputs(
        self, athlete_id: str, session_id: str, technique: str, attempt_id: str,
    ) -> dict[str, Any]:
        attempt = next(
            (
                item for item in self.attempts()
                if item["athlete_id"] == athlete_id
                and item["session_id"] == session_id
                and item["technique"] == technique
                and item["attempt_id"] == attempt_id
            ),
            None,
        )
        if attempt is None:
            raise HTTPException(status_code=404, detail="Attempt not found")

        stem = attempt["artifact_stem"]
        attempt_root = (
            self.root / "data" / "athletes" / athlete_id / session_id / technique
        )
        project_root = self.root.resolve()
        resolved_attempt = attempt_root.resolve()
        processed = (resolved_attempt / "processed").resolve()
        kinds = {
            "release_parameters": {
                "filename": f"{stem}_release_parameters.json",
                "fields": (
                    "speed_m_s", "elevation_angle_deg",
                    "horizontal_direction_deg",
                ),
            },
            "angular_momentum": {
                "filename": f"{stem}_angular_momentum.json",
                "fields": (),
            },
        }
        def unavailable(reason: str) -> dict[str, Any]:
            return {
                "availability_status": "unavailable",
                "quality_status": "unavailable",
                "reason": reason,
                "values": None,
            }

        def insufficient(reason: str) -> dict[str, Any]:
            return {
                "availability_status": "available",
                "quality_status": "insufficient_evidence",
                "reason": reason,
                "values": None,
            }

        try:
            processed.relative_to(resolved_attempt)
            resolved_attempt.relative_to(project_root)
        except ValueError:
            reason = (
                "Attempt artifacts resolve outside the project or attempt; "
                "no files were read."
            )
            return {
                "attempt_id": attempt_id,
                "release_parameters": unavailable(reason),
                "angular_momentum": unavailable(reason),
            }

        manifest_path, manifest = self._manifest_for(processed, stem)
        outputs = manifest.get("outputs") if manifest_path else None
        results: dict[str, Any] = {}
        for kind, details in kinds.items():
            filename = details["filename"]
            if not isinstance(outputs, list):
                results[kind] = unavailable(
                    "No manifest-listed output inventory is available; "
                    f"{filename} was not read."
                )
                continue
            listed = [
                output for output in outputs
                if isinstance(output, str)
                and Path(output.replace("\\", "/")).name == filename
            ]
            if not listed:
                results[kind] = unavailable(
                    f"No manifest-listed {kind.replace('_', ' ')} output "
                    f"({filename}) is present for this attempt."
                )
                continue
            if len(listed) != 1:
                results[kind] = insufficient(
                    "The manifest lists multiple candidate outputs; no value "
                    "was selected."
                )
                continue

            candidate = (self.root / listed[0]).resolve()
            try:
                candidate.relative_to(processed)
            except ValueError:
                results[kind] = insufficient(
                    "The manifest-listed output is outside this attempt's "
                    "processed directory."
                )
                continue
            if not candidate.is_file():
                results[kind] = unavailable(
                    "The manifest-listed output file is not present."
                )
                continue
            try:
                record = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                results[kind] = insufficient(
                    "The manifest-listed output is not readable JSON."
                )
                continue
            if not isinstance(record, dict):
                results[kind] = insufficient(
                    "The manifest-listed output does not contain a JSON object."
                )
                continue
            if record.get("status") == "insufficient_evidence":
                results[kind] = insufficient(
                    "The estimator marked this output insufficient; numeric "
                    "values are suppressed."
                )
                continue
            if (
                type(record.get("schema_version")) is not int
                or record["schema_version"] != 1
                or record.get("status") != "estimate"
                or record.get("attempt_id") != attempt_id
            ):
                results[kind] = insufficient(
                    "Output status or attempt identity does not match the "
                    "validated estimate contract."
                )
                continue
            uncertainty = record.get("uncertainty")
            uncertainty_status = (
                uncertainty.get("status")
                if isinstance(uncertainty, dict) else None
            )
            if uncertainty_status == "insufficient_evidence":
                results[kind] = insufficient(
                    "Output uncertainty evidence is insufficient; numeric "
                    "values are suppressed."
                )
                continue
            if uncertainty_status not in {"not_quantified", "quantified"}:
                results[kind] = insufficient(
                    "Output uncertainty status is missing or not recognized."
                )
                continue

            if kind == "release_parameters":
                values: dict[str, float] = {}
                valid = True
                for field in details["fields"]:
                    value = record.get(field)
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(float(value))
                    ):
                        valid = False
                        break
                    values[field] = float(value)
                if not valid:
                    results[kind] = insufficient(
                        "The release-parameter output is missing finite "
                        "estimate values."
                    )
                    continue
                results[kind] = {
                    "availability_status": "available",
                    "quality_status": "estimate",
                    "reason": (
                        "Uncertainty has not been quantified."
                        if uncertainty_status == "not_quantified" else
                        "Uncertainty is quantified."
                    ),
                    "uncertainty_status": uncertainty_status or "unavailable",
                    "values": values,
                }
                continue

            components = record.get("components")
            total = components.get("total") if isinstance(components, dict) else None
            if (
                record.get("units") != "kg*m^2/s"
                or not isinstance(total, list)
                or len(total) != 3
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                    for value in total
                )
            ):
                results[kind] = insufficient(
                    "The angular-momentum output has no finite aggregate "
                    "three-component estimate."
                )
                continue
            uncertainty = record.get("uncertainty")
            uncertainty_status = (
                uncertainty.get("status")
                if isinstance(uncertainty, dict) else None
            )
            results[kind] = {
                "availability_status": "available",
                "quality_status": "estimate",
                "reason": (
                    "Uncertainty has not been quantified."
                    if uncertainty_status == "not_quantified" else
                    "Uncertainty is quantified."
                ),
                "uncertainty_status": uncertainty_status or "unavailable",
                "units": "kg*m^2/s",
                "values": {"total": [float(value) for value in total]},
            }

        return {
            "attempt_id": attempt_id,
            "release_parameters": results["release_parameters"],
            "angular_momentum": results["angular_momentum"],
        }

    def attempt_review(
        self, athlete_id: str, session_id: str, technique: str, attempt_id: str,
    ) -> dict[str, Any]:
        attempt = next(
            (
                item for item in self.attempts()
                if item["athlete_id"] == athlete_id
                and item["session_id"] == session_id
                and item["technique"] == technique
                and item["attempt_id"] == attempt_id
            ),
            None,
        )
        if attempt is None:
            raise HTTPException(status_code=404, detail="Attempt not found")

        processed = (
            self.root / "data" / "athletes" / athlete_id / session_id
            / technique / "processed"
        ).resolve()
        stem = attempt["artifact_stem"]
        rows = self._read_rows(processed / f"{stem}_kinetic_chain_signals_v3.csv")
        review_profile = self._read_review_profile(
            processed / f"{stem}_review_profile.json"
        )
        annotation_metadata = self._read_annotation_camera_metadata(
            processed.parent / "annotations" / f"{stem}.json"
        )
        for field in ("camera_view", "camera_view_source"):
            if review_profile[field] is None:
                review_profile[field] = annotation_metadata[field]
        review_profile["camera_view_category"] = normalize_camera_view(
            review_profile["camera_view"]
        )
        excluded_signals = review_profile["excluded_signals"]
        try:
            release_frame = int(attempt["release_frame"])
        except (TypeError, ValueError):
            release_frame = None
        capabilities = measurement_capabilities(
            review_profile["camera_view"],
            review_profile["camera_view_source"],
            excluded_signals,
            attempt["release_frame_quality"],
        )
        if not rows:
            return {
                "release_frame": release_frame,
                "release_frame_source": attempt["release_frame_source"],
                "camera_view": review_profile["camera_view"],
                "camera_view_source": review_profile["camera_view_source"],
                "camera_view_category": review_profile["camera_view_category"],
                "excluded_signals": excluded_signals,
                "measurement_quality_notice": single_view_quality(
                    KNEE_FIELDS[0], review_profile["camera_view"],
                    camera_view_source=review_profile["camera_view_source"],
                )["reason"],
                "measurement_capabilities": capabilities,
                "unavailable_reason": "Kinetic-chain signal CSV is not available.",
                "knee_angles": [],
                "kinetic_chain": [],
                "hip_shoulder_separation": None,
                "series": [],
            }

        hand = rows[0].get("throwing_hand", "")
        knee_labels = {
            "throw_knee_angle_deg": (
                f"Throwing-side ({hand or 'unknown hand'}) knee (2D projection)"
            ),
            "support_knee_angle_deg": "Block-side knee (2D projection)",
        }
        selected: list[dict[str, Any]] = []
        for row in rows:
            try:
                seconds = float(row["seconds_from_release"])
            except (KeyError, TypeError, ValueError):
                continue
            if -1.0 <= seconds <= 0.4:
                selected.append({"row": row, "seconds": seconds})
        selected.sort(key=lambda item: item["seconds"])
        if not selected:
            return {
                "release_frame": release_frame,
                "release_frame_source": attempt["release_frame_source"],
                "camera_view": review_profile["camera_view"],
                "camera_view_source": review_profile["camera_view_source"],
                "camera_view_category": review_profile["camera_view_category"],
                "excluded_signals": excluded_signals,
                "measurement_quality_notice": single_view_quality(
                    KNEE_FIELDS[0], review_profile["camera_view"],
                    camera_view_source=review_profile["camera_view_source"],
                )["reason"],
                "measurement_capabilities": capabilities,
                "unavailable_reason": (
                    "No usable release-aligned samples were found in the "
                    "kinetic-chain signal CSV."
                ),
                "knee_angles": [],
                "kinetic_chain": [],
                "hip_shoulder_separation": None,
                "series": [],
            }
        release_row = next(
            (
                item["row"] for item in selected
                if release_frame is not None
                and item["row"].get("frame_index") == str(release_frame)
            ),
            None,
        )
        if release_row is None and selected:
            release_row = min(selected, key=lambda item: abs(item["seconds"]))["row"]

        hip_quality_by_frame: dict[str, dict[str, Any]] = {}
        manifest_path, manifest = self._manifest_for(processed, stem)
        hip_proxy_path = self._hip_proxy_path(
            processed, stem, manifest if manifest_path else {},
        )
        if hip_proxy_path is not None:
            for row in self._read_rows(hip_proxy_path):
                frame_index = row.get("frame_index", "")
                if frame_index:
                    hip_quality_by_frame[frame_index] = {
                        "usable_at_release": row.get("angle_usable", "").lower() == "true",
                        "quality_at_release": row.get("angle_quality", ""),
                    }

        def summarize(field: str, label: str, *, absolute: bool = False) -> dict[str, Any]:
            measurement_quality = single_view_quality(
                field, review_profile["camera_view"], excluded_signals.get(field),
                camera_view_source=review_profile["camera_view_source"],
            )
            if field in excluded_signals:
                return {
                    "field": field,
                    "label": label,
                    "unit": SIGNAL_UNITS.get(field, "unknown"),
                    "release_value": None,
                    "prior_median": None,
                    "samples": 0,
                    "range_min": None,
                    "range_max": None,
                    "not_assessed_reason": excluded_signals[field],
                    "availability_status": "unavailable",
                    "availability_reason": (
                        "This signal is suppressed by the review-profile exclusion."
                    ),
                    "quality_status": measurement_quality["status"],
                    "quality_reason": measurement_quality["reason"],
                }
            values: list[tuple[float, float]] = []
            prior_values: list[float] = []
            for item in selected:
                if field == SEPARATION_FIELD:
                    hip_quality = hip_quality_by_frame.get(
                        item["row"].get("frame_index", "")
                    )
                    if hip_quality is None or not hip_quality["usable_at_release"]:
                        continue
                raw = item["row"].get(field, "")
                try:
                    value = float(raw)
                except (TypeError, ValueError):
                    continue
                values.append((item["seconds"], value))
                if -0.3 <= item["seconds"] < -0.05:
                    prior_values.append(value)
            release_value = None
            if release_row is not None:
                try:
                    release_value = float(release_row.get(field, ""))
                except (TypeError, ValueError):
                    pass
                if field == SEPARATION_FIELD:
                    release_quality = hip_quality_by_frame.get(
                        release_row.get("frame_index", "")
                    )
                    if release_quality is None or not release_quality[
                        "usable_at_release"
                    ]:
                        release_value = None
            prior_median = (
                sorted(prior_values)[len(prior_values) // 2]
                if prior_values else None
            )
            if len(prior_values) > 1:
                ordered = sorted(prior_values)
                middle = len(ordered) // 2
                prior_median = (
                    (ordered[middle - 1] + ordered[middle]) / 2
                    if len(ordered) % 2 == 0 else ordered[middle]
                )
            series_key = f"abs_{field}" if absolute else field
            quality_status = measurement_quality["status"]
            quality_reason = measurement_quality["reason"]
            if field == SEPARATION_FIELD and field not in excluded_signals:
                release_hip_quality = (
                    hip_quality_by_frame.get(release_row.get("frame_index", ""))
                    if release_row is not None else None
                )
                if (
                    release_hip_quality is None
                    or not release_hip_quality["usable_at_release"]
                ):
                    detail = (
                        release_hip_quality["quality_at_release"]
                        if release_hip_quality else "no release-frame quality record"
                    )
                    quality_status = "insufficient_evidence"
                    quality_reason = (
                        "The pelvis-axis proxy did not pass its release-frame "
                        f"visibility/span quality check ({detail}); do not infer "
                        "anatomical rotation."
                    )
            return {
                "field": series_key,
                "label": label,
                "unit": SIGNAL_UNITS.get(field, "unknown"),
                "release_value": release_value,
                "prior_median": prior_median,
                "samples": len(values),
                "range_min": min((value for _, value in values), default=None),
                "range_max": max((value for _, value in values), default=None),
                "not_assessed_reason": None,
                "availability_status": (
                    "available" if values else "unavailable"
                ),
                "availability_reason": (
                    f"{len(values)} quality-checked sample(s) are available in "
                    "the review window."
                    if values else
                    "No quality-qualified samples are available in the review window."
                ),
                "quality_status": quality_status,
                "quality_reason": quality_reason,
            }

        knee_angles = [
            summarize(field, knee_labels[field]) for field in KNEE_FIELDS
        ]
        kinetic_chain = [
            summarize(field, SIGNAL_LABELS[field])
            for field in SIGNAL_LABELS
            if field not in KNEE_FIELDS and field != SEPARATION_FIELD
        ]
        separation = summarize(
            SEPARATION_FIELD,
            "Signed shoulder–pelvis axis separation (2D projection)",
        )
        separation["absolute_release_value"] = None
        separation["maximum_absolute_in_window"] = None
        separation["maximum_absolute_seconds"] = None
        separation["valid_hip_proxy_samples"] = 0
        separation["window_samples"] = len(selected)
        separation["release_quality_passed"] = None
        separation["quality_coverage_percent"] = 0.0
        release_hip_quality = (
            hip_quality_by_frame.get(release_row.get("frame_index", ""))
            if release_row is not None else None
        )
        if (
            release_row is not None
            and SEPARATION_FIELD not in excluded_signals
            and release_hip_quality is not None
            and release_hip_quality["usable_at_release"]
        ):
            try:
                separation["absolute_release_value"] = float(
                    release_row[SEPARATION_ABS_FIELD]
                )
            except (KeyError, TypeError, ValueError):
                pass

        valid_separations: list[tuple[float, float]] = []
        if SEPARATION_FIELD not in excluded_signals:
            for item in selected:
                frame_key = item["row"].get("frame_index", "")
                quality = hip_quality_by_frame.get(frame_key)
                if quality is None or not quality["usable_at_release"]:
                    continue
                try:
                    valid_separations.append((
                        item["seconds"],
                        float(item["row"][SEPARATION_ABS_FIELD]),
                    ))
                except (KeyError, TypeError, ValueError):
                    continue
        separation["valid_hip_proxy_samples"] = len(valid_separations)
        if selected:
            separation["quality_coverage_percent"] = (
                100.0 * len(valid_separations) / len(selected)
            )
        if valid_separations:
            peak_seconds, peak_value = max(valid_separations, key=lambda item: item[1])
            separation["maximum_absolute_in_window"] = peak_value
            separation["maximum_absolute_seconds"] = peak_seconds
        hip_quality = release_hip_quality
        separation["release_quality_passed"] = (
            hip_quality["usable_at_release"] if hip_quality else None
        )

        series_fields = [
            *KNEE_FIELDS,
            "throw_foot_speed_torso_lengths_s",
            "support_foot_speed_torso_lengths_s",
            "pelvis_axis_angle_deg",
            "throw_elbow_angle_deg",
            "support_elbow_angle_deg",
            "throw_wrist_speed_torso_lengths_s",
            "support_shoulder_speed_torso_lengths_s",
            SEPARATION_FIELD,
        ]
        series = []
        for item in selected:
            point: dict[str, Any] = {
                "frame_index": int(item["row"]["frame_index"]),
                "seconds_from_release": item["seconds"],
            }
            for field in series_fields:
                raw = item["row"].get(field, "")
                try:
                    point[field] = float(raw) if raw else None
                except ValueError:
                    point[field] = None
                if field in excluded_signals:
                    point[field] = None
            quality = hip_quality_by_frame.get(item["row"].get("frame_index", ""))
            if (
                quality is None
                or not quality["usable_at_release"]
                or SEPARATION_FIELD in excluded_signals
            ):
                point[SEPARATION_FIELD] = None
            series.append(point)

        return {
            "release_frame": release_frame,
            "release_frame_source": attempt["release_frame_source"],
            "camera_view": review_profile["camera_view"],
            "camera_view_source": review_profile["camera_view_source"],
            "camera_view_category": review_profile["camera_view_category"],
            "throwing_hand": hand,
            "window_before_seconds": 1.0,
            "window_after_seconds": 0.4,
            "observed_range_scope": (
                "This attempt's available samples in the release-aligned window; "
                "not a reference range or population benchmark."
            ),
            "excluded_signals": excluded_signals,
            "measurement_quality_notice": single_view_quality(
                KNEE_FIELDS[0], review_profile["camera_view"],
                camera_view_source=review_profile["camera_view_source"],
            )["reason"],
            "measurement_capabilities": capabilities,
            "knee_angles": knee_angles,
            "kinetic_chain": kinetic_chain,
            "hip_shoulder_separation": {
                **separation,
                "hip_proxy_quality": hip_quality,
                "interpretation_note": (
                    "This is the signed 2D image-plane angle between shoulder and pelvis axes. "
                    "A percentage of 'working' separation is not defined: there is no "
                    "validated target denominator, and this 2D angle is not 3D trunk twist."
                ),
            },
            "series": series,
        }

    def attempt_asset(
        self, athlete_id: str, session_id: str, technique: str,
        attempt_id: str, asset_name: str,
    ) -> Path:
        suffix = ASSET_SUFFIXES.get(asset_name)
        if suffix is None:
            raise HTTPException(status_code=404, detail="Asset not found")

        for attempt in self.attempts():
            if (
                attempt["athlete_id"] != athlete_id
                or attempt["session_id"] != session_id
                or attempt["technique"] != technique
                or attempt["attempt_id"] != attempt_id
            ):
                continue
            processed = (
                self.root / "data" / "athletes" / athlete_id / session_id
                / technique / "processed"
            ).resolve()
            stem = attempt["artifact_stem"]
            path = (processed / f"{stem}{suffix}").resolve()
            try:
                path.relative_to(processed)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Asset not found") from exc
            if attempt["assets"][asset_name] and path.is_file():
                return path
            raise HTTPException(status_code=404, detail="Asset not found")
        raise HTTPException(status_code=404, detail="Attempt not found")


class LoginRequest(BaseModel):
    username: str
    password: str


class UploadReviewRequest(BaseModel):
    camera_view: str = Field(pattern=r"^(side|front|rear|oblique|unknown)$")
    release_frame: int | None = Field(default=None, ge=0)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(pattern=r"^(admin|coach|athlete)$")
    athlete_id: str | None = Field(default=None, min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=100)


class CoachAssignmentRequest(BaseModel):
    coach_user_id: int = Field(gt=0)
    athlete_id: str = Field(min_length=1, max_length=64)


def create_app(project_root: Path | None = None) -> FastAPI:
    root = (project_root or Path(
        os.environ.get("SHOTPUT_PROJECT_ROOT", Path(__file__).resolve().parents[2])
    )).resolve()
    progress = ProjectProgress(root)
    auth = AuthStore(
        root / "data" / "auth" / "users.sqlite3",
        os.environ.get("SHOTPUT_SESSION_SECRET"),
    )
    workflows = WorkflowStore(auth.db_path)
    demo_mode = os.environ.get("SHOTPUT_DEMO_MODE", "").lower() in {
        "1", "true", "yes",
    }
    if demo_mode:
        demo_accounts = (
            ("demo-admin", "SHOTPUT_DEMO_ADMIN_PASSWORD", "admin", None, "Demo Admin"),
            ("demo-coach", "SHOTPUT_DEMO_COACH_PASSWORD", "coach", None, "Demo Coach"),
            (
                "demo-athlete", "SHOTPUT_DEMO_ATHLETE_PASSWORD", "athlete",
                "athlete_demo", "Demo Athlete",
            ),
        )
        existing_usernames = {
            item["username"] for item in auth.list_users()
        }
        accounts_to_create = [
            account for account in demo_accounts
            if account[0] not in existing_usernames
        ]
        for _, password_key, _, _, _ in accounts_to_create:
            password = os.environ.get(password_key)
            if not password or len(password) < 12:
                raise RuntimeError(
                    f"{password_key} must be set to at least 12 characters in demo mode"
                )
        passwords = {
            username: os.environ[password_key]
            for username, password_key, _, _, _ in accounts_to_create
        }

        from shotput_mlops.demo_seed import seed_demo_data

        seed_demo_data(root)
        for username, _, role, athlete_id, display_name in accounts_to_create:
            auth.create_user(
                username, passwords[username], role, athlete_id, display_name,
            )
    app = FastAPI(
        title="Shotput MLOps Progress API",
        description="Authenticated project progress, upload workflows, and review artifacts.",
        version="1.0.0",
    )
    app.state.progress = progress
    app.state.auth = auth
    app.state.workflows = workflows

    def current_user(request: Request) -> User:
        user = auth.get_session_user(request.cookies.get("shotput_session"))
        if user is None:
            raise HTTPException(status_code=401, detail="Login required")
        return user

    def require_coach(request: Request) -> User:
        user = current_user(request)
        if user.role not in {"admin", "coach"}:
            raise HTTPException(status_code=403, detail="Coach or admin access required")
        return user

    def require_admin(request: Request) -> User:
        user = current_user(request)
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        return user

    def scope_attempts(request: Request) -> list[dict[str, Any]]:
        user = current_user(request)
        attempts = progress.attempts()
        if user.role == "athlete":
            attempts = [
                attempt for attempt in attempts
                if attempt["athlete_id"] == user.athlete_id
            ]
        return attempts

    def require_attempt_scope(
        request: Request, athlete_id: str,
    ) -> User:
        user = current_user(request)
        if user.role == "athlete" and user.athlete_id != athlete_id:
            raise HTTPException(status_code=403, detail="Attempt access denied")
        return user

    def require_entry_scope(request: Request, entry: dict[str, Any]) -> User:
        user = current_user(request)
        if user.role == "athlete" and user.athlete_id != entry["athlete_id"]:
            raise HTTPException(status_code=403, detail="Entry access denied")
        return user

    def entry_file(entry: dict[str, Any], field: str) -> Path:
        path = (root / str(entry[field])).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Entry file not found") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Entry file not found")
        return path

    def attempt_video_path(attempt: dict[str, Any]) -> Path:
        athlete_id = str(attempt["athlete_id"])
        session_id = str(attempt["session_id"])
        technique = str(attempt["technique"])
        stem = str(attempt["artifact_stem"])
        attempt_dir = (
            root / "data" / "athletes" / athlete_id / session_id / technique
        ).resolve()
        annotation_path = attempt_dir / "annotations" / f"{stem}.json"
        if not annotation_path.is_file():
            raise HTTPException(status_code=404, detail="Source video not found")
        config = json.loads(annotation_path.read_text(encoding="utf-8"))
        video_value = config.get("video_path") if isinstance(config, dict) else None
        if not isinstance(video_value, str) or not video_value.strip():
            raise HTTPException(status_code=404, detail="Source video not found")
        raw_dir = (attempt_dir / "raw").resolve()
        video_value_path = Path(video_value)
        video_path = (
            video_value_path if video_value_path.is_absolute()
            else (root / video_value_path)
        ).resolve()
        try:
            video_path.relative_to(raw_dir)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Source video not found") from exc
        if video_path.suffix.lower() not in VIDEO_SUFFIXES or not video_path.is_file():
            raise HTTPException(status_code=404, detail="Source video not found")
        return video_path

    def has_attempt_video(attempt: dict[str, Any]) -> bool:
        try:
            attempt_video_path(attempt)
        except HTTPException as exc:
            if exc.status_code == 404:
                return False
            raise
        return True

    def legacy_entry_id(attempt: dict[str, Any]) -> str:
        identity = "|".join(
            str(attempt[field])
            for field in ("athlete_id", "session_id", "technique", "attempt_id")
        )
        return "legacy_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]

    def legacy_entry_date(attempt: dict[str, Any]) -> tuple[str, str]:
        config_path = (
            root / "data" / "athletes" / str(attempt["athlete_id"])
            / str(attempt["session_id"]) / str(attempt["technique"]) / "annotations"
            / f'{attempt["artifact_stem"]}.json'
        )
        if config_path.is_file():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(config, dict):
                configured_date = config.get("entry_date") or config.get("date")
                if isinstance(configured_date, str):
                    try:
                        return date.fromisoformat(configured_date).isoformat(), "annotation"
                    except ValueError:
                        pass
        review_path = (
            root / "data" / "athletes" / str(attempt["athlete_id"])
            / str(attempt["session_id"]) / str(attempt["technique"]) / "processed"
            / f'{attempt["artifact_stem"]}_athlete_review.html'
        )
        if review_path.is_file():
            return (
                datetime.fromtimestamp(review_path.stat().st_mtime, timezone.utc)
                .date().isoformat(),
                "artifact timestamp",
            )
        return "unknown", "unknown"

    def run_pipeline(entry_id: str) -> None:
        entry = workflows.get_entry(entry_id)
        if entry is None:
            raise RuntimeError(f"Upload entry disappeared before pipeline run: {entry_id}")
        config_path = entry_file(entry, "config_relpath")
        script_path = Path(__file__).resolve().parents[2] / "scripts" / (
            "run_standing_throw_pipeline.py"
        )
        try:
            subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--config",
                    str(config_path),
                ],
                cwd=str(root),
                check=True,
                capture_output=True,
                text=True,
                timeout=60 * 60,
            )
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or str(exc))[-4000:]
            workflows.update_status(entry_id, "failed", details)
        except (OSError, subprocess.SubprocessError) as exc:
            workflows.update_status(entry_id, "failed", str(exc))
        else:
            workflows.update_status(entry_id, "complete")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/auth/login")
    def login(payload: LoginRequest):
        user = auth.authenticate(payload.username, payload.password)
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid username or password")
        token = auth.create_session(user)
        response = JSONResponse(content={
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "athlete_id": user.athlete_id,
            "display_name": user.display_name,
        })
        secure = os.environ.get("SHOTPUT_COOKIE_SECURE", "").lower() in {
            "1", "true", "yes"
        }
        response.set_cookie(
            "shotput_session",
            token,
            httponly=True,
            samesite="lax",
            secure=secure,
            max_age=60 * 60 * 24 * 7,
        )
        return response

    @app.post("/api/auth/logout")
    def logout(request: Request):
        auth.delete_session(request.cookies.get("shotput_session"))
        response = JSONResponse(content={"status": "ok"})
        response.delete_cookie("shotput_session")
        return response

    @app.get("/api/auth/me")
    def auth_me(request: Request) -> dict[str, Any]:
        user = current_user(request)
        return {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "athlete_id": user.athlete_id,
            "display_name": user.display_name,
        }

    @app.get("/api/runtime")
    def get_runtime() -> dict[str, bool]:
        return {"demo_mode": demo_mode}

    @app.get("/api/athletes")
    def get_athletes(request: Request) -> list[str]:
        user = current_user(request)
        if user.role == "athlete":
            return [user.athlete_id] if user.athlete_id else []
        athlete_ids = {
            attempt["athlete_id"] for attempt in progress.attempts()
        }
        athlete_ids.update(
            entry["athlete_id"] for entry in workflows.list_entries()
        )
        athlete_ids.update(
            item["athlete_id"] for item in auth.list_users()
            if item["role"] == "athlete" and item["enabled"] and item["athlete_id"]
        )
        athletes_root = root / "data" / "athletes"
        if athletes_root.is_dir():
            athlete_ids.update(
                path.name for path in athletes_root.iterdir()
                if path.is_dir() and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", path.name)
            )
        return sorted(athlete_ids)

    @app.get("/api/techniques")
    def get_techniques(request: Request) -> list[dict[str, Any]]:
        current_user(request)
        return [
            {
                "id": protocol.id,
                "family": protocol.family,
                "display_label": protocol.display_label,
                "supported_contexts": list(protocol.supported_contexts),
                "default_context_hint": protocol.default_context_hint,
            }
            for protocol in TECHNIQUE_PROTOCOLS
        ]

    @app.post("/api/uploads", status_code=201)
    async def upload_attempt(
        request: Request,
        file: UploadFile = File(...),
        entry_date: date = Form(...),
        throw_style: str = Form(...),
        attempt_context: str = Form("unknown"),
        throwing_hand: str = Form(...),
        camera_view: str = Form(...),
        notes: str = Form(""),
        athlete_id: str | None = Form(None),
    ) -> dict[str, Any]:
        user = current_user(request)
        if user.role == "athlete":
            if not user.athlete_id:
                raise HTTPException(status_code=403, detail="Athlete account is not linked")
            if athlete_id and athlete_id != user.athlete_id:
                raise HTTPException(status_code=403, detail="Athlete upload scope denied")
            target_athlete = user.athlete_id
        else:
            require_coach(request)
            if not athlete_id:
                raise HTTPException(status_code=422, detail="athlete_id is required")
            target_athlete = athlete_id
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", target_athlete):
            raise HTTPException(status_code=422, detail="Invalid athlete_id")
        if throw_style not in THROW_STYLE_TECHNIQUES:
            raise HTTPException(status_code=422, detail="Invalid throw_style")
        if attempt_context not in {"competition", "training", "unknown"}:
            raise HTTPException(
                status_code=422,
                detail="attempt_context must be competition, training, or unknown",
            )
        try:
            selection = select_protocol(
                THROW_STYLE_TECHNIQUES[throw_style],
                None if attempt_context == "unknown" else attempt_context,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if throwing_hand not in {"left", "right"}:
            raise HTTPException(status_code=422, detail="throwing_hand must be left or right")
        if camera_view not in CAMERA_VIEWS:
            raise HTTPException(status_code=422, detail="Invalid camera_view")
        if len(notes) > 2000:
            raise HTTPException(status_code=422, detail="Notes must be 2000 characters or fewer")

        original_name = file.filename or ""
        suffix = Path(original_name.replace("\\", "/")).suffix.lower()
        if suffix not in VIDEO_SUFFIXES:
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported video extension. Allowed: {', '.join(sorted(VIDEO_SUFFIXES))}",
            )
        try:
            max_upload_bytes = int(os.environ.get("SHOTPUT_MAX_UPLOAD_BYTES", 500 * 1024 * 1024))
        except ValueError as exc:
            raise RuntimeError("SHOTPUT_MAX_UPLOAD_BYTES must be an integer") from exc
        if max_upload_bytes <= 0:
            raise RuntimeError("SHOTPUT_MAX_UPLOAD_BYTES must be greater than zero")

        entry_id = uuid.uuid4().hex
        attempt_id = f"attempt_{uuid.uuid4().hex[:12]}"
        session_id = f"session_{entry_date:%Y%m%d}_{uuid.uuid4().hex[:8]}"
        technique = selection.protocol.id
        stored_throw_style = (
            "standing"
            if selection.protocol.id == "standing_power_position"
            else selection.protocol.id
        )
        athletes_root = (root / "data" / "athletes").resolve()
        athlete_dir = athletes_root / target_athlete
        athlete_dir.mkdir(parents=True, exist_ok=True)
        resolved_athlete_dir = athlete_dir.resolve()
        try:
            resolved_athlete_dir.relative_to(athletes_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid athlete storage path") from exc
        attempt_dir = resolved_athlete_dir / session_id / technique
        attempt_dir.mkdir(parents=True, exist_ok=False)
        resolved_attempt_dir = attempt_dir.resolve()
        try:
            resolved_attempt_dir.relative_to(athletes_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid athlete storage path") from exc

        raw_dir = resolved_attempt_dir / "raw"
        annotations_dir = resolved_attempt_dir / "annotations"
        raw_dir.mkdir()
        annotations_dir.mkdir()
        video_path = raw_dir / f"{attempt_id}{suffix}"
        temp_path = raw_dir / f".{attempt_id}.uploading{suffix}"
        config_path = annotations_dir / f"{attempt_id}.json"
        config_temp = annotations_dir / f".{attempt_id}.json.tmp"
        size = 0
        try:
            with temp_path.open("xb") as output:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_upload_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"Video exceeds the {max_upload_bytes}-byte upload limit",
                        )
                    output.write(chunk)
            if size == 0:
                raise HTTPException(status_code=400, detail="Uploaded video is empty")

            capture = cv2.VideoCapture(str(temp_path))
            try:
                if not capture.isOpened():
                    raise HTTPException(status_code=400, detail="Could not decode uploaded video")
                decoded, frame = capture.read()
                if not decoded or frame is None:
                    raise HTTPException(status_code=400, detail="Uploaded video has no decodable frames")
                reported_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
                frame_count = max(1, int(reported_frames)) if reported_frames > 0 else 1
            finally:
                capture.release()

            camera_source = "unknown" if camera_view == "unknown" else "visual_estimate"
            os.replace(temp_path, video_path)
            config = {
                "schema_version": 1,
                "athlete_id": target_athlete,
                "session_id": session_id,
                "attempt_id": attempt_id,
                "throw_style": stored_throw_style,
                "selected_throw_style_input": throw_style,
                "technique_selection": asdict(selection),
                "attempt_context": selection.context,
                "competition_profile": CompetitionProfile().to_dict(),
                "camera_view": camera_view,
                "camera_view_source": camera_source,
                "protocol": (
                    "standing_power_position"
                    if selection.protocol.id == "standing_power_position" else None
                ),
                "video_path": video_path.relative_to(root).as_posix(),
                "throwing_hand": throwing_hand,
                "release_frame": None,
                "window_before_seconds": 1.0,
                "window_after_seconds": 0.4,
                "exclude_landmarks": [],
                "limb_notes": "",
            }
            config_temp.write_text(json.dumps(config, indent=2), encoding="utf-8")
            os.replace(config_temp, config_path)
            workflows.create_entry({
                "entry_id": entry_id,
                "athlete_id": target_athlete,
                "session_id": session_id,
                "technique": technique,
                "attempt_id": attempt_id,
                "entry_date": entry_date.isoformat(),
                "throw_style": stored_throw_style,
                "throwing_hand": throwing_hand,
                "camera_view": camera_view,
                "camera_view_source": camera_source,
                "notes": notes.strip(),
                "video_relpath": video_path.relative_to(root).as_posix(),
                "config_relpath": config_path.relative_to(root).as_posix(),
                "frame_count": frame_count,
                "status": "awaiting_review",
                "created_by": user.id,
            })
        except (OSError, sqlite3.Error):
            video_path.unlink(missing_ok=True)
            config_path.unlink(missing_ok=True)
            raise
        finally:
            temp_path.unlink(missing_ok=True)
            config_temp.unlink(missing_ok=True)
            await file.close()

        return {
            "entry_id": entry_id,
            "athlete_id": target_athlete,
            "session_id": session_id,
            "technique": technique,
            "attempt_id": attempt_id,
            "entry_date": entry_date.isoformat(),
            "throw_style": stored_throw_style,
            "technique_protocol_id": selection.protocol.id,
            "attempt_context": selection.context,
            "status": "awaiting_review",
            "frame_count": frame_count,
        }

    @app.get("/api/review-queue")
    def get_review_queue(request: Request) -> list[dict[str, Any]]:
        require_coach(request)
        entries = workflows.list_review_queue()
        for entry in entries:
            config = json.loads(
                entry_file(entry, "config_relpath").read_text(encoding="utf-8")
            )
            selection = config.get("technique_selection", {})
            protocol = selection.get("protocol", {})
            entry["technique_protocol_id"] = protocol.get("id")
            entry["technique_label"] = protocol.get("display_label")
            entry["attempt_context"] = config.get("attempt_context")
            entry["competition_profile"] = config.get("competition_profile")
        return entries

    @app.get("/api/uploads/{entry_id}/frame")
    def get_upload_frame(
        entry_id: str,
        frame_index: int,
        request: Request,
    ) -> Response:
        require_coach(request)
        entry = workflows.get_entry(entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Upload entry not found")
        if not 0 <= frame_index < entry["frame_count"]:
            raise HTTPException(status_code=422, detail="Frame index is outside the video")

        video_path = entry_file(entry, "video_relpath")
        capture = cv2.VideoCapture(str(video_path))
        try:
            if not capture.isOpened():
                raise HTTPException(status_code=422, detail="Could not decode uploaded video")
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            decoded, frame = capture.read()
            if not decoded or frame is None:
                raise HTTPException(status_code=422, detail="Could not decode requested video frame")
            encoded, image = cv2.imencode(".jpg", frame)
            if not encoded:
                raise HTTPException(status_code=500, detail="Could not encode requested video frame")
            return Response(content=image.tobytes(), media_type="image/jpeg")
        finally:
            capture.release()

    @app.put("/api/uploads/{entry_id}/review")
    def review_upload(
        entry_id: str,
        payload: UploadReviewRequest,
        request: Request,
    ) -> dict[str, Any]:
        require_coach(request)
        entry = workflows.get_entry(entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Upload entry not found")
        if entry["status"] not in {"awaiting_review", "failed", "ready_for_analysis"}:
            raise HTTPException(status_code=409, detail="Upload is not awaiting review")
        source = "unknown" if payload.camera_view == "unknown" else "human_confirmed"
        try:
            validate_camera_view_record(payload.camera_view, source)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if entry["throw_style"] == "standing":
            if payload.release_frame is None:
                raise HTTPException(status_code=422, detail="A confirmed release frame is required")
            if payload.release_frame >= entry["frame_count"]:
                raise HTTPException(status_code=422, detail="Release frame is outside the video")
            status = "ready_for_analysis"
        else:
            status = "not_supported"
        config_path = entry_file(entry, "config_relpath")
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["camera_view"] = payload.camera_view
        config["camera_view_source"] = source
        config["release_frame"] = (
            payload.release_frame if entry["throw_style"] == "standing" else None
        )
        config["protocol"] = (
            "standing_power_position" if entry["throw_style"] == "standing" else None
        )
        temp_config = config_path.with_suffix(".json.tmp")
        temp_config.write_text(json.dumps(config, indent=2), encoding="utf-8")
        os.replace(temp_config, config_path)
        workflows.update_review(
            entry_id,
            payload.camera_view,
            source,
            payload.release_frame if entry["throw_style"] == "standing" else None,
            status,
        )
        return {"entry_id": entry_id, "status": status, "camera_view_source": source}

    @app.post("/api/uploads/{entry_id}/run", status_code=202)
    def run_upload_pipeline(
        entry_id: str,
        request: Request,
        background_tasks: BackgroundTasks,
    ) -> dict[str, Any]:
        require_coach(request)
        entry = workflows.get_entry(entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Upload entry not found")
        if entry["throw_style"] != "standing":
            raise HTTPException(
                status_code=409,
                detail="The current pipeline analyses standing throws only",
            )
        if entry["status"] != "ready_for_analysis" or entry["release_frame"] is None:
            raise HTTPException(status_code=409, detail="Coach review is required before analysis")
        if not (root / "models" / "pose_landmarker_lite.task").is_file():
            raise HTTPException(
                status_code=503,
                detail="The pose model is not installed on this service; analysis cannot run",
            )
        workflows.update_status(entry_id, "processing")
        background_tasks.add_task(run_pipeline, entry_id)
        return {"entry_id": entry_id, "status": "processing"}

    @app.get("/api/progress")
    def get_progress(request: Request) -> list[dict[str, str]]:
        current_user(request)
        return progress.progress_log()

    @app.get("/api/backlog")
    def get_backlog(request: Request) -> list[dict[str, str]]:
        current_user(request)
        return progress.backlog()

    @app.get("/api/attempts")
    def get_attempts(request: Request) -> list[dict[str, Any]]:
        return scope_attempts(request)

    @app.get("/api/measurement-capabilities")
    def get_measurement_capabilities(
        request: Request,
        camera_view: str = "unknown",
        camera_view_source: str | None = None,
    ) -> dict[str, Any]:
        current_user(request)
        if camera_view not in CAMERA_VIEWS:
            raise HTTPException(status_code=422, detail="Invalid camera_view")
        if camera_view_source not in {
            None, "human_confirmed", "visual_estimate", "unknown",
        }:
            raise HTTPException(
                status_code=422, detail="Invalid camera_view_source"
            )
        return measurement_capabilities(camera_view, camera_view_source)

    @app.get("/api/rule-review/contract")
    def get_rule_review_contract(request: Request) -> dict[str, Any]:
        current_user(request)
        return contract_payload()

    @app.get("/api/log")
    def get_video_log(
        request: Request,
        athlete_id: str | None = None,
    ) -> list[dict[str, Any]]:
        user = current_user(request)
        if user.role == "athlete":
            if athlete_id and athlete_id != user.athlete_id:
                raise HTTPException(status_code=403, detail="Athlete log scope denied")
            athlete_filter = user.athlete_id
        else:
            athlete_filter = athlete_id

        uploads = workflows.list_entries(athlete_filter)
        all_attempts = progress.attempts()
        upload_keys = {
            (row["athlete_id"], row["session_id"], row["technique"], row["attempt_id"])
            for row in uploads
        }
        entries = [
            {
                "entry_id": row["entry_id"],
                "athlete_id": row["athlete_id"],
                "session_id": row["session_id"],
                "technique": row["technique"],
                "attempt_id": row["attempt_id"],
                "entry_date": row["entry_date"],
                "date_source": "upload",
                "throw_style": row["throw_style"],
                "throwing_hand": row["throwing_hand"],
                "camera_view": row["camera_view"],
                "notes": row["notes"],
                "status": row["status"],
                "error": row["error"],
                "video_available": (root / row["video_relpath"]).is_file(),
                "analysis_available": any(
                    attempt["athlete_id"] == row["athlete_id"]
                    and attempt["session_id"] == row["session_id"]
                    and attempt["technique"] == row["technique"]
                    and attempt["attempt_id"] == row["attempt_id"]
                    for attempt in all_attempts
                ),
                "uploaded": True,
            }
            for row in uploads
        ]
        for attempt in all_attempts:
            if athlete_filter and attempt["athlete_id"] != athlete_filter:
                continue
            key = (
                attempt["athlete_id"],
                attempt["session_id"],
                attempt["technique"],
                attempt["attempt_id"],
            )
            if key in upload_keys:
                continue
            entry_date, date_source = legacy_entry_date(attempt)
            entries.append({
                "entry_id": legacy_entry_id(attempt),
                "athlete_id": attempt["athlete_id"],
                "session_id": attempt["session_id"],
                "technique": attempt["technique"],
                "attempt_id": attempt["attempt_id"],
                "entry_date": entry_date,
                "date_source": date_source,
                "throw_style": attempt.get("throw_style"),
                "throwing_hand": None,
                "camera_view": None,
                "notes": "",
                "status": attempt["status"],
                "error": None,
                "video_available": has_attempt_video(attempt),
                "analysis_available": True,
                "uploaded": False,
            })
        return sorted(
            entries,
            key=lambda item: (
                item["entry_date"] != "unknown",
                item["entry_date"],
                item["entry_id"],
            ),
            reverse=True,
        )

    @app.get("/api/log/{entry_id}/video")
    def get_log_video(entry_id: str, request: Request) -> FileResponse:
        entry = workflows.get_entry(entry_id)
        if entry is not None:
            require_entry_scope(request, entry)
            path = entry_file(entry, "video_relpath")
        else:
            attempt = next(
                (item for item in scope_attempts(request)
                 if legacy_entry_id(item) == entry_id),
                None,
            )
            if attempt is None:
                raise HTTPException(status_code=404, detail="Log entry not found")
            path = attempt_video_path(attempt)
        return FileResponse(
            path,
            media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        )

    @app.get("/api/log/{entry_id}/analysis")
    def get_log_analysis(entry_id: str, request: Request) -> dict[str, Any]:
        entry = workflows.get_entry(entry_id)
        if entry is not None:
            require_entry_scope(request, entry)
            attempt = next(
                (
                    item for item in progress.attempts()
                    if item["athlete_id"] == entry["athlete_id"]
                    and item["session_id"] == entry["session_id"]
                    and item["technique"] == entry["technique"]
                    and item["attempt_id"] == entry["attempt_id"]
                ),
                None,
            )
        else:
            attempt = next(
                (item for item in scope_attempts(request)
                 if legacy_entry_id(item) == entry_id),
                None,
            )
        if attempt is None:
            raise HTTPException(
                status_code=409,
                detail="Analysis is not available until the pipeline completes",
            )
        return progress.attempt_review(
            attempt["athlete_id"],
            attempt["session_id"],
            attempt["technique"],
            attempt["attempt_id"],
        )

    @app.get("/api/admin/users")
    def get_admin_users(request: Request) -> list[dict[str, Any]]:
        require_admin(request)
        return auth.list_users()

    @app.post("/api/admin/users", status_code=201)
    def create_admin_user(
        payload: UserCreateRequest,
        request: Request,
    ) -> dict[str, Any]:
        require_admin(request)
        if not payload.display_name.strip():
            raise HTTPException(status_code=422, detail="display_name cannot be empty")
        if payload.role == "athlete":
            if not payload.athlete_id or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,64}", payload.athlete_id
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Athlete users require a valid athlete_id",
                )
        try:
            created = auth.create_user(
                payload.username,
                payload.password,
                payload.role,
                payload.athlete_id,
                payload.display_name.strip(),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Username already exists") from exc
        return {
            "id": created.id,
            "username": created.username,
            "role": created.role,
            "athlete_id": created.athlete_id,
            "display_name": created.display_name,
            "enabled": True,
        }

    @app.post("/api/admin/users/{user_id}/disable")
    def disable_admin_user(user_id: int, request: Request) -> dict[str, str]:
        admin = require_admin(request)
        user = auth.get_user(user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        if user.id == admin.id:
            raise HTTPException(status_code=409, detail="You cannot disable your own account")
        users = auth.list_users()
        enabled_admins = [
            item for item in users if item["role"] == "admin" and item["enabled"]
        ]
        if user.role == "admin" and len(enabled_admins) <= 1:
            raise HTTPException(status_code=409, detail="Cannot disable the last admin")
        if not auth.disable_user(user_id):
            raise HTTPException(status_code=404, detail="User not found")
        return {"status": "disabled"}

    @app.get("/api/admin/coach-assignments")
    def get_coach_assignments(request: Request) -> list[dict[str, Any]]:
        require_admin(request)
        return workflows.coach_assignments()

    @app.post("/api/admin/coach-assignments", status_code=201)
    def assign_coach(
        payload: CoachAssignmentRequest,
        request: Request,
    ) -> dict[str, str]:
        admin = require_admin(request)
        coach = auth.get_user(payload.coach_user_id)
        if (
            coach is None
            or coach.role != "coach"
            or not any(
                item["id"] == coach.id and item["enabled"]
                for item in auth.list_users()
            )
        ):
            raise HTTPException(status_code=422, detail="coach_user_id must identify a coach")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", payload.athlete_id):
            raise HTTPException(status_code=422, detail="Invalid athlete_id")
        workflows.assign_coach(coach.id, payload.athlete_id, admin.id)
        return {"status": "assigned"}

    @app.delete("/api/admin/coach-assignments")
    def remove_coach_assignment(
        request: Request,
        coach_user_id: int,
        athlete_id: str,
    ) -> dict[str, str]:
        require_admin(request)
        workflows.remove_coach_assignment(coach_user_id, athlete_id)
        return {"status": "removed"}

    @app.get("/api/overview")
    def get_overview(request: Request) -> dict[str, Any]:
        current_user(request)
        backlog = progress.backlog()
        attempts = scope_attempts(request)
        statuses: dict[str, int] = {}
        for row in backlog:
            status = row["Status"].strip() or "Unspecified"
            statuses[status] = statuses.get(status, 0) + 1
        return {
            "project": "Shotput MLOps",
            "backlog_total": len(backlog),
            "backlog_statuses": statuses,
            "progress_entries": len(progress.progress_log()),
            "attempts_total": len(attempts),
            "attempts_complete": sum(
                attempt["status"] == "complete" for attempt in attempts
            ),
        }

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}"
        "/assets/{asset_name}"
    )
    def get_attempt_asset(
        request: Request, athlete_id: str, session_id: str, technique: str,
        attempt_id: str, asset_name: str,
    ) -> FileResponse:
        require_attempt_scope(request, athlete_id)
        path = progress.attempt_asset(
            athlete_id, session_id, technique, attempt_id, asset_name
        )
        return FileResponse(path, media_type="image/png")

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}/review"
    )
    def get_attempt_review(
        request: Request, athlete_id: str, session_id: str, technique: str,
        attempt_id: str,
    ) -> dict[str, Any]:
        require_attempt_scope(request, athlete_id)
        return progress.attempt_review(
            athlete_id, session_id, technique, attempt_id
        )

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}/insights"
    )
    def get_attempt_insights(
        request: Request, athlete_id: str, session_id: str, technique: str,
        attempt_id: str,
    ) -> dict[str, Any]:
        require_attempt_scope(request, athlete_id)
        return progress.attempt_insights(
            athlete_id, session_id, technique, attempt_id
        )

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}"
        "/advanced-outputs"
    )
    def get_attempt_advanced_outputs(
        request: Request, athlete_id: str, session_id: str, technique: str,
        attempt_id: str,
    ) -> dict[str, Any]:
        require_attempt_scope(request, athlete_id)
        return progress.attempt_advanced_outputs(
            athlete_id, session_id, technique, attempt_id
        )

    frontend_setting = os.environ.get("SHOTPUT_FRONTEND_DIST")
    frontend_dir = Path(frontend_setting).resolve() if frontend_setting else None
    if frontend_dir is not None and frontend_dir.is_dir():
        assets_dir = frontend_dir / "assets"
        if assets_dir.is_dir():
            app.mount(
                "/assets",
                StaticFiles(directory=assets_dir),
                name="frontend-assets",
            )

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_frontend(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")
            requested = (frontend_dir / full_path).resolve()
            try:
                requested.relative_to(frontend_dir)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Not found") from exc
            if full_path and requested.is_file():
                return FileResponse(requested)
            index_path = frontend_dir / "index.html"
            if not index_path.is_file():
                raise HTTPException(status_code=404, detail="Frontend not built")
            return FileResponse(index_path)

    @app.exception_handler(FileNotFoundError)
    async def missing_progress_file(_, exc: FileNotFoundError) -> Any:
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=503, content={"detail": str(exc)})

    return app


app = create_app()
