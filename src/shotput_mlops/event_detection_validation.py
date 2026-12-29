"""Evaluate event candidates against explicitly reviewed frame intervals."""
from __future__ import annotations

from typing import Any, Mapping


def evaluate_event_detection(record: Mapping[str, Any]) -> dict[str, Any]:
    """Compare same-type events using one-to-one interval matching.

    Reviewed coverage must include both positive and negative frames for the
    named event. Predictions outside it are excluded rather than counted as
    false positives. The function makes no claim about annotation correctness.
    """
    attempt = record.get("attempt_id")
    event_type = record.get("event_type")
    frame_count = record.get("frame_count")
    tolerance = record.get("tolerance_frames")
    if (not isinstance(attempt, str) or not attempt.strip()
            or not isinstance(event_type, str) or not event_type.strip()
            or type(frame_count) is not int or frame_count <= 0
            or type(tolerance) is not int or tolerance < 0
            or record.get("coverage_human_reviewed") is not True):
        raise ValueError("Attempt, event type, frame count, tolerance and reviewed coverage are required")

    def intervals(name: str) -> list[tuple[int, int]]:
        raw = record.get(name)
        if not isinstance(raw, list) or len(raw) > 300:
            raise ValueError(f"{name} must be a list of at most 300 frame ranges")
        output = []
        for item in raw:
            if (not isinstance(item, (list, tuple)) or len(item) != 2
                    or any(type(v) is not int for v in item)
                    or not 0 <= item[0] <= item[1] < frame_count):
                raise ValueError(f"{name} contains an invalid inclusive frame range")
            output.append((item[0], item[1]))
        return output

    coverage = sorted(intervals("reviewed_ranges"))
    if not coverage:
        raise ValueError("reviewed_ranges cannot be empty")
    merged: list[list[int]] = []
    for start, end in coverage:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    def covered(interval: tuple[int, int]) -> bool:
        return any(start <= interval[0] and interval[1] <= end for start, end in merged)

    def coverage_index(interval: tuple[int, int]) -> int:
        return next(index for index, (start, end) in enumerate(merged)
                    if start <= interval[0] and interval[1] <= end)

    references = intervals("reference_events")
    predictions = intervals("predicted_events")
    if any(not covered(item) for item in references):
        raise ValueError("reference events must be inside reviewed coverage")
    scored = [item for item in predictions if covered(item)]
    excluded = len(predictions) - len(scored)
    reference_coverage = [coverage_index(item) for item in references]
    prediction_coverage = [coverage_index(item) for item in scored]

    # Maximum bipartite matching prevents one broad prediction from matching
    # multiple references and avoids order-dependent greedy matching.
    matches: dict[int, int] = {}

    def assign(prediction: int, visited: set[int]) -> bool:
        p_start, p_end = scored[prediction]
        for ref, (r_start, r_end) in enumerate(references):
            if (ref in visited or prediction_coverage[prediction] != reference_coverage[ref]
                    or p_end + tolerance < r_start or r_end + tolerance < p_start):
                continue
            visited.add(ref)
            if ref not in matches or assign(matches[ref], visited):
                matches[ref] = prediction
                return True
        return False

    for prediction in range(len(scored)):
        assign(prediction, set())
    true_positive = len(matches)
    false_positive = len(scored) - true_positive
    false_negative = len(references) - true_positive
    return {
        "attempt_id": attempt, "event_type": event_type, "tolerance_frames": tolerance,
        "reviewed_frame_count": sum(end - start + 1 for start, end in merged),
        "true_positives": true_positive, "false_positives": false_positive,
        "false_negatives": false_negative, "excluded_predictions": excluded,
        "precision": true_positive / len(scored) if scored else None,
        "recall": true_positive / len(references) if references else None,
        "limitations": "Descriptive agreement with the supplied reviewer labels for this recording; not proof of accuracy, generalization, or an official rule decision.",
    }
