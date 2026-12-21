"""Bounded technique choices and explicit per-attempt selections.

Registry entries describe supported contexts; ``default_context_hint`` is
informational only. A selection always requires an explicit attempt context.
Technique and context are never inferred from video.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

TechniqueFamily = Literal[
    "stationary",
    "step_shuffle",
    "linear_glide",
    "rotational",
    "seated_put",
    "unknown",
]
AttemptContext = Literal["competition", "training"]
ConfirmationProvenance = Literal[
    "unconfirmed",
    "coach_confirmed",
    "athlete_confirmed",
    "competition_record",
]

ATTEMPT_CONTEXTS: tuple[AttemptContext, ...] = ("competition", "training")
CONFIRMATION_PROVENANCES: tuple[ConfirmationProvenance, ...] = (
    "unconfirmed",
    "coach_confirmed",
    "athlete_confirmed",
    "competition_record",
)


@dataclass(frozen=True, slots=True)
class TechniqueProtocol:
    id: str
    family: TechniqueFamily
    display_label: str
    supported_contexts: tuple[AttemptContext, ...]
    default_context_hint: AttemptContext | None


@dataclass(frozen=True, slots=True)
class TechniqueSelection:
    protocol: TechniqueProtocol
    context: AttemptContext | None
    confirmation_provenance: ConfirmationProvenance = "unconfirmed"

    def __post_init__(self) -> None:
        if TECHNIQUE_REGISTRY.get(self.protocol.id) is not self.protocol:
            raise ValueError("protocol must come from the bounded technique registry")
        if self.context is not None and self.context not in ATTEMPT_CONTEXTS:
            raise ValueError("context must be competition, training, or None")
        if (
            self.context is not None
            and self.context not in self.protocol.supported_contexts
        ):
            raise ValueError(
                f"{self.protocol.id} does not support the {self.context} context"
            )
        if self.confirmation_provenance not in CONFIRMATION_PROVENANCES:
            raise ValueError("confirmation_provenance is not supported")
        if (
            self.protocol.id == "unknown_unconfirmed"
            and self.confirmation_provenance != "unconfirmed"
        ):
            raise ValueError("unknown_unconfirmed cannot have a confirmation source")


_BOTH_CONTEXTS = ATTEMPT_CONTEXTS
_COMPETITION_HINT = "competition"
_TRAINING_HINT = "training"

TECHNIQUE_PROTOCOLS: tuple[TechniqueProtocol, ...] = (
    TechniqueProtocol("front_end", "stationary", "Front-End (Local Training Label)", ("training",), _TRAINING_HINT),
    TechniqueProtocol("front_standing", "stationary", "Front Standing", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("side_standing", "stationary", "Side Standing", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("standing_unspecified", "stationary", "Standing (Variant Unspecified)", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("standing_power_position", "stationary", "Power Position", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("side_shuffle", "step_shuffle", "Side Shuffle", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("step_back", "step_shuffle", "Step Back", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("step_through", "step_shuffle", "Step Through", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("short_glide", "linear_glide", "Short Glide", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("half_glide", "linear_glide", "Half Glide", ("training",), _TRAINING_HINT),
    TechniqueProtocol("full_glide", "linear_glide", "Full Glide", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("quarter_turn", "rotational", "Quarter Turn", ("training",), _TRAINING_HINT),
    TechniqueProtocol("half_turn", "rotational", "Half Turn", ("training",), _TRAINING_HINT),
    TechniqueProtocol("three_quarter_turn", "rotational", "Three-Quarter Turn", ("training",), _TRAINING_HINT),
    TechniqueProtocol("full_turn", "rotational", "Full Turn", ("training",), _TRAINING_HINT),
    TechniqueProtocol("south_african", "rotational", "South African", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("south_african_step_in", "rotational", "South African Step-In", ("training",), _TRAINING_HINT),
    TechniqueProtocol("full_spin", "rotational", "Full Spin", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol("seated_put", "seated_put", "Seated Put (Setup Unspecified)", _BOTH_CONTEXTS, _COMPETITION_HINT),
    TechniqueProtocol(
        "seated_put_with_holding_bar",
        "seated_put",
        "Seated Put (With Holding Bar)",
        _BOTH_CONTEXTS,
        _COMPETITION_HINT,
    ),
    TechniqueProtocol(
        "seated_put_without_holding_bar",
        "seated_put",
        "Seated Put (Without Holding Bar)",
        _BOTH_CONTEXTS,
        _COMPETITION_HINT,
    ),
    TechniqueProtocol("unknown_unconfirmed", "unknown", "Unknown / Unconfirmed", _BOTH_CONTEXTS, None),
)

TECHNIQUE_REGISTRY = MappingProxyType(
    {protocol.id: protocol for protocol in TECHNIQUE_PROTOCOLS}
)
LEGACY_PROTOCOL_ALIASES = MappingProxyType(
    {"standing": "standing_power_position"}
)


def get_protocol(protocol_id: str) -> TechniqueProtocol:
    """Return a registered protocol, accepting the legacy standing alias."""
    canonical_id = LEGACY_PROTOCOL_ALIASES.get(protocol_id, protocol_id)
    try:
        return TECHNIQUE_REGISTRY[canonical_id]
    except KeyError as error:
        raise ValueError(f"Unknown technique protocol: {protocol_id}") from error


def select_protocol(
    protocol_id: str,
    context: AttemptContext | None,
    confirmation_provenance: ConfirmationProvenance = "unconfirmed",
) -> TechniqueSelection:
    """Select a registered protocol and explicitly record this attempt's context."""
    protocol = get_protocol(protocol_id)
    return TechniqueSelection(protocol, context, confirmation_provenance)
