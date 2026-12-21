# Release-parameter estimate contract

This module accepts a human-reviewed shot track containing calibrated 3D positions.
It does not detect the shot, infer release from an arm angle, or accept 2D pose
landmarks as a physical measurement.

## Required evidence

- Validated 3D camera calibration and spatial scale
- Human-reviewed shot track identity
- Human-confirmed release frame
- Known constant frame rate
- Three or more consecutive visible post-release 3D positions

Any missing or failed prerequisite returns `insufficient_evidence`. Post-release
frame gaps are not interpolated.

## Outputs

When evidence passes:

- Release position in the declared world frame
- 3D velocity vector
- Speed
- Elevation angle
- Horizontal direction

The current method fits a linear trajectory over a short post-release segment.
It does not model drag or grant official-measurement status. Uncertainty is
explicitly not quantified and the estimate must not be presented as review-ready
or official. The module always reports `not_reported` for official distance and
physical landing position.
