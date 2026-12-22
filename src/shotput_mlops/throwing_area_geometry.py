"""Validation and readiness gating for local throwing-area geometry records.

This module validates manually supplied world-frame geometry only. It does not
detect field markings, calibrate video, or convert image coordinates.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


_GEOMETRY_STATES = {"confirmed", "uncertain", "missing"}
_CALIBRATION_STATES = {"validated", "unvalidated", "failed", "missing"}
_PROVENANCE_STATES = {"confirmed", "unconfirmed", "unknown"}
_STOPBOARD_REGION_IDS = ("inner_face", "top_surface", "outer_face")
_ROOT_KEYS = {
    "schema_version", "recording_id", "geometry_status", "world_frame",
    "circle_boundary", "stopboard_regions", "transverse_line",
    "sector_boundaries", "calibration", "provenance", "uncertainty",
}


def _keys(value: Mapping[str, Any], expected: set[str], field: str) -> None:
    missing = expected - value.keys()
    extra = value.keys() - expected
    details = []
    if missing:
        details.append(f"missing {', '.join(sorted(missing))}")
    if extra:
        details.append(f"unexpected {', '.join(sorted(extra))}")
    if details:
        raise ValueError(f"{field} has {'; '.join(details)}")


def _nonempty(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be a finite number")
    return number


def _point(value: object, field: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{field} must be a two-coordinate world point")
    return (
        _finite_number(value[0], f"{field}[0]"),
        _finite_number(value[1], f"{field}[1]"),
    )


def _point3(value: object, field: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{field} must be a three-coordinate world point")
    return (
        _finite_number(value[0], f"{field}[0]"),
        _finite_number(value[1], f"{field}[1]"),
        _finite_number(value[2], f"{field}[2]"),
    )


def _timestamp(value: object, field: str) -> None:
    _nonempty(value, field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")


def _nullable_text(value: object, field: str) -> None:
    if value is not None:
        _nonempty(value, field)


def _component_status(component: Mapping[str, Any], field: str) -> str:
    status = component.get("status")
    if not isinstance(status, str) or status not in _GEOMETRY_STATES:
        raise ValueError(f"{field}.status is unsupported")
    return status


def _require_confirmed_or_null(status: str, geometry: object, field: str) -> bool:
    if status == "confirmed":
        if geometry is None:
            raise ValueError(f"{field} geometry is required when status is confirmed")
        return True
    if geometry is not None:
        raise ValueError(f"{field} geometry must be null unless status is confirmed")
    return False


def _validate_simple_polygon(vertices: object, field: str) -> None:
    if not isinstance(vertices, (list, tuple)) or len(vertices) < 3:
        raise ValueError(f"{field} must contain at least three world points")
    points = [_point(point, f"{field}[{index}]") for index, point in enumerate(vertices)]
    if len(set(points)) != len(points):
        raise ValueError(f"{field} must not repeat vertices")
    area_twice = 0.0
    for index, point in enumerate(points):
        following = points[(index + 1) % len(points)]
        area_twice += point[0] * following[1] - following[0] * point[1]
    if not math.isfinite(area_twice):
        raise ValueError(f"{field} must form a finite polygon")

    def orientation(a: tuple[float, float], b: tuple[float, float],
                    c: tuple[float, float]) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def on_segment(a: tuple[float, float], b: tuple[float, float],
                   p: tuple[float, float]) -> bool:
        return (
            min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
        )

    def intersects(a: tuple[float, float], b: tuple[float, float],
                   c: tuple[float, float], d: tuple[float, float]) -> bool:
        first = orientation(a, b, c)
        second = orientation(a, b, d)
        third = orientation(c, d, a)
        fourth = orientation(c, d, b)
        if not all(math.isfinite(value) for value in (first, second, third, fourth)):
            raise ValueError(f"{field} contains coordinates outside safe polygon dimensions")
        if first == 0 and on_segment(a, b, c):
            return True
        if second == 0 and on_segment(a, b, d):
            return True
        if third == 0 and on_segment(c, d, a):
            return True
        if fourth == 0 and on_segment(c, d, b):
            return True
        return (first > 0) != (second > 0) and (third > 0) != (fourth > 0)

    count = len(points)
    for first in range(count):
        first_next = (first + 1) % count
        for second in range(first + 1, count):
            second_next = (second + 1) % count
            if first == second or first_next == second or second_next == first:
                continue
            if intersects(points[first], points[first_next], points[second], points[second_next]):
                raise ValueError(f"{field} must not self-intersect")
    if area_twice == 0:
        raise ValueError(f"{field} must form a non-degenerate polygon")


def _validate_planar_polygon(vertices: object, field: str) -> None:
    if not isinstance(vertices, (list, tuple)) or len(vertices) < 3:
        raise ValueError(f"{field} must contain at least three 3D world points")
    points = [_point3(point, f"{field}[{index}]") for index, point in enumerate(vertices)]
    if len(set(points)) != len(points):
        raise ValueError(f"{field} must not repeat vertices")

    origin = points[0]
    normal: tuple[float, float, float] | None = None
    for first_index in range(1, len(points)):
        first = tuple(points[first_index][axis] - origin[axis] for axis in range(3))
        if not all(math.isfinite(value) for value in first):
            raise ValueError(f"{field} has coordinates outside safe polygon dimensions")
        for second_index in range(first_index + 1, len(points)):
            second = tuple(points[second_index][axis] - origin[axis] for axis in range(3))
            if not all(math.isfinite(value) for value in second):
                raise ValueError(f"{field} has coordinates outside safe polygon dimensions")
            cross = (
                first[1] * second[2] - first[2] * second[1],
                first[2] * second[0] - first[0] * second[2],
                first[0] * second[1] - first[1] * second[0],
            )
            if not all(math.isfinite(value) for value in cross):
                raise ValueError(f"{field} has coordinates outside safe polygon dimensions")
            magnitude = math.hypot(*cross)
            if magnitude > 0:
                normal = tuple(component / magnitude for component in cross)
                break
        if normal is not None:
            break
    if normal is None:
        raise ValueError(f"{field} must form a non-degenerate planar polygon")

    extent = max(
        1.0,
        *(abs(points[index][axis] - origin[axis])
          for index in range(len(points)) for axis in range(3)),
    )
    planarity_tolerance = 1e-9 * extent
    for point in points[1:]:
        delta = tuple(point[axis] - origin[axis] for axis in range(3))
        distance = sum(delta[axis] * normal[axis] for axis in range(3))
        if not math.isfinite(distance) or abs(distance) > planarity_tolerance:
            raise ValueError(f"{field} vertices must lie in one plane")

    dropped_axis = max(range(3), key=lambda axis: abs(normal[axis]))
    projected = [
        tuple(point[axis] for axis in range(3) if axis != dropped_axis)
        for point in points
    ]
    _validate_simple_polygon(projected, field)


def validate_throwing_area_geometry(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a version-1 geometry record and report conservative readiness.

    Invalid shape, dimensions, state labels, or non-finite numeric values raise
    ``ValueError``. Valid but incomplete or uncertain records are preserved as
    valid records with ``measurement_ready=False`` and explicit blockers.
    """
    if not isinstance(record, Mapping):
        raise ValueError("record must be an object")
    _keys(record, _ROOT_KEYS, "record")
    if type(record.get("schema_version")) is not int or record["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    _nonempty(record.get("recording_id"), "recording_id")
    geometry_status = record.get("geometry_status")
    if not isinstance(geometry_status, str) or geometry_status not in _GEOMETRY_STATES:
        raise ValueError("geometry_status is unsupported")

    world = record.get("world_frame")
    if not isinstance(world, Mapping):
        raise ValueError("world_frame must be an object")
    _keys(world, {
        "coordinate_frame_id", "origin_description", "units", "handedness", "x_axis_description",
        "y_axis_description", "z_axis_description",
    }, "world_frame")
    for name in (
        "coordinate_frame_id", "origin_description", "x_axis_description", "y_axis_description",
        "z_axis_description",
    ):
        _nonempty(world[name], f"world_frame.{name}")
    if world["units"] != "m":
        raise ValueError("world_frame.units must be m")
    if world["handedness"] != "right_handed":
        raise ValueError("world_frame.handedness must be right_handed")

    blockers: list[str] = []
    if geometry_status != "confirmed":
        blockers.append(f"geometry_status_{geometry_status}")

    circle = record.get("circle_boundary")
    if not isinstance(circle, Mapping):
        raise ValueError("circle_boundary must be an object")
    _keys(circle, {"status", "center_xy_m", "radius_m"}, "circle_boundary")
    circle_status = _component_status(circle, "circle_boundary")
    center, radius = circle.get("center_xy_m"), circle.get("radius_m")
    if _require_confirmed_or_null(circle_status, center, "circle_boundary.center_xy_m"):
        _point(center, "circle_boundary.center_xy_m")
    if circle_status == "confirmed":
        if isinstance(radius, bool) or not isinstance(radius, (int, float)):
            raise ValueError("circle_boundary.radius_m must be positive and finite")
        if _finite_number(radius, "circle_boundary.radius_m") <= 0:
            raise ValueError("circle_boundary.radius_m must be positive and finite")
    elif radius is not None:
        raise ValueError("circle_boundary.radius_m must be null unless status is confirmed")
    if circle_status != "confirmed":
        blockers.append(f"circle_boundary_{circle_status}")

    board = record.get("stopboard_regions")
    if not isinstance(board, Mapping):
        raise ValueError("stopboard_regions must be an object")
    _keys(board, {"regions"}, "stopboard_regions")
    regions = board.get("regions")
    if not isinstance(regions, (list, tuple)) or len(regions) != len(_STOPBOARD_REGION_IDS):
        raise ValueError(
            "stopboard_regions.regions must contain inner_face, top_surface, and outer_face"
        )
    region_ids: set[str] = set()
    for index, region in enumerate(regions):
        field = f"stopboard_regions.regions[{index}]"
        if not isinstance(region, Mapping):
            raise ValueError(f"{field} must be an object")
        _keys(region, {"region_id", "status", "vertices_xyz_m"}, field)
        region_id = region.get("region_id")
        if not isinstance(region_id, str) or region_id not in _STOPBOARD_REGION_IDS:
            raise ValueError(f"{field}.region_id must be inner_face, top_surface, or outer_face")
        if region_id in region_ids:
            raise ValueError("stopboard region identifiers must be unique")
        region_ids.add(region_id)
        region_status = _component_status(region, field)
        vertices = region.get("vertices_xyz_m")
        if _require_confirmed_or_null(region_status, vertices, f"{field}.vertices_xyz_m"):
            _validate_planar_polygon(vertices, f"{field}.vertices_xyz_m")
        if region_status != "confirmed":
            blockers.append(f"stopboard_region_{region_id}_{region_status}")
    if region_ids != set(_STOPBOARD_REGION_IDS):
        raise ValueError("stopboard_regions must identify inner_face, top_surface, and outer_face")

    transverse = record.get("transverse_line")
    if not isinstance(transverse, Mapping):
        raise ValueError("transverse_line must be an object")
    _keys(transverse, {"status", "endpoints_xy_m"}, "transverse_line")
    transverse_status = _component_status(transverse, "transverse_line")
    endpoints = transverse.get("endpoints_xy_m")
    if _require_confirmed_or_null(transverse_status, endpoints, "transverse_line.endpoints_xy_m"):
        if not isinstance(endpoints, (list, tuple)) or len(endpoints) != 2:
            raise ValueError("transverse_line.endpoints_xy_m must contain exactly two points")
        first = _point(endpoints[0], "transverse_line.endpoints_xy_m[0]")
        second = _point(endpoints[1], "transverse_line.endpoints_xy_m[1]")
        delta = (second[0] - first[0], second[1] - first[1])
        if first == second or not all(math.isfinite(value) for value in delta):
            raise ValueError("transverse_line endpoints must be distinct and finite")
    if transverse_status != "confirmed":
        blockers.append(f"transverse_line_{transverse_status}")

    sector = record.get("sector_boundaries")
    if not isinstance(sector, Mapping):
        raise ValueError("sector_boundaries must be an object")
    _keys(sector, {"status", "rays"}, "sector_boundaries")
    sector_status = _component_status(sector, "sector_boundaries")
    rays = sector.get("rays")
    if _require_confirmed_or_null(sector_status, rays, "sector_boundaries.rays"):
        if not isinstance(rays, (list, tuple)) or len(rays) != 2:
            raise ValueError("sector_boundaries.rays must contain exactly two rays")
        starts = []
        directions = []
        for index, ray in enumerate(rays):
            field = f"sector_boundaries.rays[{index}]"
            if not isinstance(ray, Mapping):
                raise ValueError(f"{field} must be an object")
            _keys(ray, {"start_xy_m", "end_xy_m"}, field)
            start = _point(ray["start_xy_m"], f"{field}.start_xy_m")
            end = _point(ray["end_xy_m"], f"{field}.end_xy_m")
            direction = (end[0] - start[0], end[1] - start[1])
            if direction == (0, 0) or not all(math.isfinite(value) for value in direction):
                raise ValueError(f"{field} must have distinct finite endpoints")
            starts.append(start)
            directions.append(direction)
        if starts[0] != starts[1]:
            raise ValueError("sector boundary rays must share a start point")
        cross = directions[0][0] * directions[1][1] - directions[0][1] * directions[1][0]
        if not math.isfinite(cross) or cross == 0:
            raise ValueError("sector boundary rays must define a finite nonzero angle")
    if sector_status != "confirmed":
        blockers.append(f"sector_boundaries_{sector_status}")

    calibration = record.get("calibration")
    if not isinstance(calibration, Mapping):
        raise ValueError("calibration must be an object")
    _keys(calibration, {"status", "method", "reference", "calibrated_at"}, "calibration")
    calibration_status = calibration.get("status")
    if not isinstance(calibration_status, str) or calibration_status not in _CALIBRATION_STATES:
        raise ValueError("calibration.status is unsupported")
    for name in ("method", "reference"):
        _nullable_text(calibration.get(name), f"calibration.{name}")
    calibrated_at = calibration.get("calibrated_at")
    if calibrated_at is not None:
        _timestamp(calibrated_at, "calibration.calibrated_at")
    if calibration_status == "validated":
        if any(calibration.get(name) is None for name in ("method", "reference", "calibrated_at")):
            raise ValueError("validated calibration requires method, reference, and calibrated_at")
    else:
        blockers.append(f"calibration_{calibration_status}")

    provenance = record.get("provenance")
    if not isinstance(provenance, Mapping):
        raise ValueError("provenance must be an object")
    _keys(provenance, {
        "status", "source_type", "source_reference", "confirmed_by", "confirmed_at",
    }, "provenance")
    provenance_status = provenance.get("status")
    if not isinstance(provenance_status, str) or provenance_status not in _PROVENANCE_STATES:
        raise ValueError("provenance.status is unsupported")
    for name in ("source_type", "source_reference", "confirmed_by"):
        _nullable_text(provenance.get(name), f"provenance.{name}")
    confirmed_at = provenance.get("confirmed_at")
    if confirmed_at is not None:
        _timestamp(confirmed_at, "provenance.confirmed_at")
    if provenance_status == "confirmed":
        if any(provenance.get(name) is None for name in (
            "source_type", "source_reference", "confirmed_by", "confirmed_at",
        )):
            raise ValueError("confirmed provenance requires source and human confirmation details")
    else:
        blockers.append(f"provenance_{provenance_status}")

    uncertainty = record.get("uncertainty")
    if not isinstance(uncertainty, Mapping):
        raise ValueError("uncertainty must be an object")
    _keys(uncertainty, {"boundary_position_m", "calibration_m"}, "uncertainty")
    for name in ("boundary_position_m", "calibration_m"):
        value = uncertainty.get(name)
        if value is None:
            blockers.append(f"uncertainty_{name}_missing")
            continue
        if _finite_number(value, f"uncertainty.{name}") < 0:
            raise ValueError(f"uncertainty.{name} must be non-negative")

    return {
        "recording_id": record["recording_id"],
        "geometry_status": geometry_status,
        "measurement_ready": not blockers,
        "blockers": blockers,
    }


def load_throwing_area_geometry(
    recording_root: str | Path,
    relative_path: str | Path = Path("processed") / "throwing_area_geometry.json",
) -> dict[str, Any]:
    """Load a local record only when its path resolves inside its recording root."""
    root = Path(recording_root).resolve()
    raw_path = str(relative_path)
    windows_path = PureWindowsPath(raw_path)
    posix_path = PurePosixPath(raw_path.replace("\\", "/"))
    if (
        not raw_path.strip()
        or ":" in raw_path
        or windows_path.is_absolute()
        or windows_path.drive
        or posix_path.is_absolute()
        or any(part in ("", ".", "..") for part in posix_path.parts)
    ):
        raise ValueError("geometry path must be a safe relative path inside the recording")
    candidate = (root / Path(*posix_path.parts)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("geometry path must resolve inside the recording") from exc
    with candidate.open("r", encoding="utf-8") as file:
        record = json.load(file)
    return validate_throwing_area_geometry(record)
