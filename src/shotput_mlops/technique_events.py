"""Human-reviewed, attempt-level technique and phase-event evidence.

This module stores observations only. It does not infer a sport class, technique,
event timing, or technique quality.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

AttemptContext = Literal["competition", "training"]
Approach = Literal[
    "stationary",
    "step_shuffle",
    "linear_glide",
    "rotational",
    "seated_put",
    "unknown",
]
LabelSource = Literal["human_reviewer", "coach_confirmed", "unknown"]
ThrowingHand = Literal["left", "right", "unknown"]
Recovery = Literal["reverse", "non_reverse", "unknown"]
CameraView = Literal["side", "front", "rear", "oblique", "unknown"]
ReviewOutcome = Literal["visible", "ambiguous", "not_visible", "not_observed"]
LandmarkStatus = Literal[
    "available",
    "anatomical_unavailable",
    "occluded",
    "tracking_error",
    "not_assessed",
]

_REVIEW_OUTCOMES = ("visible", "ambiguous", "not_visible", "not_observed")


def _validate_optional_range(
    start: int | None,
    end: int | None,
    frame_count: int,
    *,
    required: bool,
    name: str,
) -> None:
    if start is None or end is None:
        if required or start is not None or end is not None:
            raise ValueError(f"{name} must have both frame bounds")
        return
    if start < 0 or end < start or end >= frame_count:
        raise ValueError(f"{name} must be an inclusive range within the clip")


@dataclass(frozen=True)
class CameraEvidence:
    camera_id: str
    view: CameraView
    fps: float | None

    def __post_init__(self) -> None:
        if not self.camera_id.strip():
            raise ValueError("camera_id cannot be empty")
        if self.view not in ("side", "front", "rear", "oblique", "unknown"):
            raise ValueError("unsupported camera view")
        if self.fps is not None and self.fps <= 0:
            raise ValueError("fps must be positive when known")


@dataclass(frozen=True)
class PhaseCoverage:
    """Reviewer assessment of whether a named phase is supported by this clip."""

    phase: str
    outcome: ReviewOutcome
    frame_start: int | None = None
    frame_end: int | None = None
    note: str = ""

    def validate(self, frame_count: int) -> None:
        if not self.phase.strip():
            raise ValueError("phase cannot be empty")
        if self.outcome not in _REVIEW_OUTCOMES:
            raise ValueError("unsupported phase coverage outcome")
        _validate_optional_range(
            self.frame_start,
            self.frame_end,
            frame_count,
            required=self.outcome in ("visible", "ambiguous"),
            name="phase coverage",
        )
        if self.outcome in ("ambiguous", "not_visible", "not_observed"):
            if not self.note.strip():
                raise ValueError("uncertain phase coverage requires a reason")


@dataclass(frozen=True)
class EventFrameRange:
    """A reviewer-marked event or candidate range; frame bounds are inclusive."""

    order_index: int
    event_name: str
    phase: str
    outcome: ReviewOutcome
    frame_start: int | None = None
    frame_end: int | None = None
    confidence: float | None = None
    note: str = ""

    def validate(self, frame_count: int) -> None:
        if self.order_index < 0:
            raise ValueError("event order_index cannot be negative")
        if not self.event_name.strip() or not self.phase.strip():
            raise ValueError("event_name and phase cannot be empty")
        if self.outcome not in _REVIEW_OUTCOMES:
            raise ValueError("unsupported event outcome")
        _validate_optional_range(
            self.frame_start,
            self.frame_end,
            frame_count,
            required=self.outcome in ("visible", "ambiguous"),
            name="event frame range",
        )
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if self.outcome in ("ambiguous", "not_visible", "not_observed"):
            if not self.note.strip():
                raise ValueError("uncertain event outcomes require a reason")


@dataclass(frozen=True)
class SeatedSetup:
    seat_type: str | None
    orientation: Literal["front", "side", "unknown"]
    stationary_at_start: ReviewOutcome
    seat_contact_through_landing: ReviewOutcome
    note: str = ""

    def __post_init__(self) -> None:
        if self.orientation not in ("front", "side", "unknown"):
            raise ValueError("unsupported seated setup orientation")
        if self.stationary_at_start not in _REVIEW_OUTCOMES:
            raise ValueError("unsupported stationary setup outcome")
        if self.seat_contact_through_landing not in _REVIEW_OUTCOMES:
            raise ValueError("unsupported seat contact outcome")


@dataclass(frozen=True)
class HoldingBarMetadata:
    present: bool | None
    used_for_support: bool | None
    description: str = ""
    inspection_reference: str | None = None


@dataclass(frozen=True)
class LandmarkEvidence:
    """Availability of an anatomical landmark, separate from image/tracker limits."""

    landmark: str
    status: LandmarkStatus
    note: str = ""

    def __post_init__(self) -> None:
        if not self.landmark.strip():
            raise ValueError("landmark cannot be empty")
        if self.status not in (
            "available",
            "anatomical_unavailable",
            "occluded",
            "tracking_error",
            "not_assessed",
        ):
            raise ValueError("unsupported landmark status")


@dataclass(frozen=True)
class TechniqueEventEvidence:
    """One evidence record for one physical attempt and its camera clip."""

    attempt_id: str
    reviewer_id: str
    context: AttemptContext
    approach: Approach
    approach_source: LabelSource
    variant: str | None
    throwing_hand: ThrowingHand
    recovery: Recovery
    camera: CameraEvidence
    frame_count: int
    visible_phase_coverage: tuple[PhaseCoverage, ...] = ()
    events: tuple[EventFrameRange, ...] = ()
    seated_setup: SeatedSetup | None = None
    holding_bar: HoldingBarMetadata | None = None
    landmarks: tuple[LandmarkEvidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("attempt_id cannot be empty")
        if not self.reviewer_id.strip():
            raise ValueError("reviewer_id cannot be empty")
        if self.context not in ("competition", "training"):
            raise ValueError("context must be competition or training")
        if self.approach not in (
            "stationary", "step_shuffle", "linear_glide", "rotational",
            "seated_put", "unknown",
        ):
            raise ValueError("unsupported approach")
        if self.approach_source not in (
            "human_reviewer", "coach_confirmed", "unknown"
        ):
            raise ValueError("unsupported approach source")
        if (self.approach == "unknown") != (self.approach_source == "unknown"):
            raise ValueError("unknown approach and source must be recorded together")
        if self.throwing_hand not in ("left", "right", "unknown"):
            raise ValueError("unsupported throwing hand")
        if self.recovery not in ("reverse", "non_reverse", "unknown"):
            raise ValueError("unsupported recovery")
        if self.frame_count < 1:
            raise ValueError("frame_count must be positive")
        if self.approach == "seated_put":
            if self.seated_setup is None or self.holding_bar is None:
                raise ValueError(
                    "seated approaches require seated setup and holding-bar metadata"
                )
        elif self.seated_setup is not None or self.holding_bar is not None:
            raise ValueError(
                "seated setup and holding-bar metadata require a seated approach"
            )

        phase_names: set[str] = set()
        for coverage in self.visible_phase_coverage:
            coverage.validate(self.frame_count)
            if coverage.phase in phase_names:
                raise ValueError(f"duplicate phase coverage: {coverage.phase}")
            phase_names.add(coverage.phase)

        order_indices = [event.order_index for event in self.events]
        if order_indices != list(range(len(self.events))):
            raise ValueError("events must be ordered with contiguous zero-based indices")
        visible_phases = {
            coverage.phase
            for coverage in self.visible_phase_coverage
            if coverage.outcome == "visible"
        }
        for event in self.events:
            event.validate(self.frame_count)
            if event.outcome == "not_observed" and event.phase not in visible_phases:
                raise ValueError(
                    "not_observed requires visible coverage of the event's phase"
                )


__all__ = [
    "AttemptContext",
    "Approach",
    "CameraEvidence",
    "CameraView",
    "EventFrameRange",
    "HoldingBarMetadata",
    "LandmarkEvidence",
    "LandmarkStatus",
    "LabelSource",
    "PhaseCoverage",
    "Recovery",
    "ReviewOutcome",
    "SeatedSetup",
    "TechniqueEventEvidence",
    "ThrowingHand",
]
