"""Independent, provenance-aware competition profile contract.

This module stores selected competition context; it does not derive profile
values from video or implement a rules-to-equipment lookup.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import StrEnum
import math
from typing import Any


class ConfirmationStatus(StrEnum):
    CONFIRMED = "confirmed"
    UNCONFIRMED = "unconfirmed"
    UNKNOWN = "unknown"


class SportClassStatus(StrEnum):
    CONFIRMED = "confirmed"
    NOT_APPLICABLE = "not_applicable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ProfileProvenance:
    """Source and human confirmation for the selected competition profile."""

    status: ConfirmationStatus = ConfirmationStatus.UNKNOWN
    source_type: str | None = None
    source_reference: str | None = None
    confirmed_by: str | None = None
    confirmed_at: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, ConfirmationStatus):
            raise ValueError("status must be a supported confirmation state")
        for name in ("source_type", "source_reference", "confirmed_by", "confirmed_at"):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise ValueError(f"{name} cannot be blank")
        if self.status == ConfirmationStatus.CONFIRMED:
            if not self.source_type or not self.source_reference:
                raise ValueError("confirmed profile requires source_type and source_reference")
            if not self.confirmed_by or not self.confirmed_at:
                raise ValueError("confirmed profile requires confirmed_by and confirmed_at")
            _validate_timestamp(self.confirmed_at, "confirmed_at")


@dataclass(frozen=True)
class SportClass:
    """Human-confirmed class selection, or an explicit unknown/not-applicable state."""

    status: SportClassStatus = SportClassStatus.UNKNOWN
    value: str | None = None
    source_reference: str | None = None
    confirmed_by: str | None = None
    confirmed_at: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, SportClassStatus):
            raise ValueError("status must be a supported sport-class state")
        for name in ("value", "source_reference", "confirmed_by", "confirmed_at"):
            item = getattr(self, name)
            if item is not None and not item.strip():
                raise ValueError(f"{name} cannot be blank")
        if self.status == SportClassStatus.CONFIRMED:
            if not self.value or not self.source_reference:
                raise ValueError("confirmed sport class requires value and source_reference")
            if not self.confirmed_by or not self.confirmed_at:
                raise ValueError("confirmed sport class requires human confirmation")
            _validate_timestamp(self.confirmed_at, "sport_class.confirmed_at")
        elif self.value is not None:
            raise ValueError("value is only allowed for a confirmed sport class")
        if self.status == SportClassStatus.NOT_APPLICABLE:
            if not self.source_reference or not self.confirmed_by or not self.confirmed_at:
                raise ValueError("not_applicable sport class requires human confirmation")
            _validate_timestamp(self.confirmed_at, "sport_class.confirmed_at")


@dataclass(frozen=True)
class ProfileException:
    """A specific approved exception recorded by reference, not copied rule text."""

    exception_id: str
    source_reference: str
    confirmed_by: str
    confirmed_at: str

    def __post_init__(self) -> None:
        for name in (
            "exception_id", "source_reference", "confirmed_by", "confirmed_at",
        ):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} cannot be empty")
        _validate_timestamp(self.confirmed_at, "exception.confirmed_at")


@dataclass(frozen=True)
class CompetitionProfile:
    """Explicit context for selecting checks; unknown fields remain unknown."""

    governing_body: str | None = None
    rule_edition: str | None = None
    rules_effective_date: str | None = None
    event: str | None = None
    age_group: str | None = None
    category: str | None = None
    sport_class: SportClass = field(default_factory=SportClass)
    actual_implement_mass_kg: float | None = None
    mass_measurement_reference: str | None = None
    provenance: ProfileProvenance = field(default_factory=ProfileProvenance)
    exceptions: tuple[ProfileException, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.provenance, ProfileProvenance):
            raise ValueError("provenance must be a ProfileProvenance record")
        if not isinstance(self.sport_class, SportClass):
            raise ValueError("sport_class must be a SportClass record")
        for name in (
            "governing_body", "rule_edition", "event", "age_group", "category",
            "mass_measurement_reference",
        ):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise ValueError(f"{name} cannot be blank")
        if self.rules_effective_date is not None:
            try:
                date.fromisoformat(self.rules_effective_date)
            except ValueError as exc:
                raise ValueError("rules_effective_date must be an ISO date") from exc
        if self.actual_implement_mass_kg is not None:
            if (
                isinstance(self.actual_implement_mass_kg, bool)
                or not math.isfinite(self.actual_implement_mass_kg)
                or self.actual_implement_mass_kg <= 0
            ):
                raise ValueError("actual_implement_mass_kg must be a positive finite number")
        if self.actual_implement_mass_kg is not None and not self.mass_measurement_reference:
            raise ValueError("measured implement mass requires mass_measurement_reference")
        if any(not isinstance(item, ProfileException) for item in self.exceptions):
            raise ValueError("exceptions must contain ProfileException records")
        exception_ids = [item.exception_id for item in self.exceptions]
        if len(exception_ids) != len(set(exception_ids)):
            raise ValueError("exception_id values must be unique")

    def rule_check_readiness(self) -> "RuleCheckReadiness":
        """Return whether profile-dependent checks can run without defaults."""
        missing: list[str] = []
        for name in (
            "governing_body", "rule_edition", "rules_effective_date", "event",
            "age_group", "category",
        ):
            if getattr(self, name) is None:
                missing.append(name)
        if self.provenance.status != ConfirmationStatus.CONFIRMED:
            missing.append("confirmed_profile_provenance")
        if self.actual_implement_mass_kg is None:
            missing.append("actual_implement_mass_kg")
        elif self.mass_measurement_reference is None:
            missing.append("mass_measurement_reference")
        if self.sport_class.status == SportClassStatus.UNKNOWN:
            missing.append("human_confirmed_sport_class_or_not_applicable")
        return RuleCheckReadiness(ready=not missing, missing_inputs=tuple(missing))

    def to_dict(self) -> dict[str, Any]:
        """Serialize the profile without deriving or substituting any values."""
        result = asdict(self)
        result["provenance"]["status"] = self.provenance.status.value
        result["sport_class"]["status"] = self.sport_class.status.value
        return result


@dataclass(frozen=True)
class RuleCheckReadiness:
    ready: bool
    missing_inputs: tuple[str, ...]


def _validate_timestamp(value: str, field_name: str) -> None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name} must be an ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone")
