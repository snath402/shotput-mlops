"""Read-only local API for the project progress dashboard."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from shotput_mlops.multiview import ( 
    normalize_camera_view, release_event_quality,single_view_quality, 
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
            if not values:
                quality_status = "unavailable"
                quality_reason = (
                    "No quality-qualified samples are available in the review window."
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
            SEPARATION_FIELD, "Signed shoulder–pelvis axis separation"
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


def create_app(project_root: Path | None = None) -> FastAPI:
    root = project_root or Path(
        os.environ.get("SHOTPUT_PROJECT_ROOT", Path(__file__).resolve().parents[2])
    )
    progress = ProjectProgress(root)
    app = FastAPI(
        title="Shotput MLOps Progress API",
        description="Read-only local project progress and curated review artifacts.",
        version="1.0.0",
    )
    app.state.progress = progress

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/progress")
    def get_progress() -> list[dict[str, str]]:
        return progress.progress_log()

    @app.get("/api/backlog")
    def get_backlog() -> list[dict[str, str]]:
        return progress.backlog()

    @app.get("/api/attempts")
    def get_attempts() -> list[dict[str, Any]]:
        return progress.attempts()

    @app.get("/api/overview")
    def get_overview() -> dict[str, Any]:
        backlog = progress.backlog()
        attempts = progress.attempts()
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
        athlete_id: str, session_id: str, technique: str,
        attempt_id: str, asset_name: str,
    ) -> FileResponse:
        path = progress.attempt_asset(
            athlete_id, session_id, technique, attempt_id, asset_name
        )
        return FileResponse(path, media_type="image/png")

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}/review"
    )
    def get_attempt_review(
        athlete_id: str, session_id: str, technique: str, attempt_id: str,
    ) -> dict[str, Any]:
        return progress.attempt_review(
            athlete_id, session_id, technique, attempt_id
        )

    @app.get(
        "/api/attempts/{athlete_id}/{session_id}/{technique}/{attempt_id}/insights"
    )
    def get_attempt_insights(
        athlete_id: str, session_id: str, technique: str, attempt_id: str,
    ) -> dict[str, Any]:
        return progress.attempt_insights(
            athlete_id, session_id, technique, attempt_id
        )

    @app.exception_handler(FileNotFoundError)
    async def missing_progress_file(_, exc: FileNotFoundError) -> Any:
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=503, content={"detail": str(exc)})

    return app


app = create_app()
