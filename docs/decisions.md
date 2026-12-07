# Decisions

## 2026-10-24 — Start with shot put

The project starts with shot-put throw analysis because that is the most specific and differentiating part of the original problem. Gym, plyometrics, and cardio are later extensions with separate data and evaluation needs.

## 2026-10-24 — Evidence-linked feedback

Every generated observation should point to its source timestamps, measurements, and confidence. If the video does not support a claim, the system should say so instead of guessing.

## 2026-10-24 — Data audit before model selection

Camera views, frame rates, occlusion, and clip quality determine which approach is viable. The first milestone audits available footage before committing to a pose model or cloud platform.

## 2026-11-15 — Separate identity from movement comparison

Athlete identity is assigned from verified metadata or explicit human confirmation, never inferred from clothing, appearance, or pose landmarks. Pose landmarks and quality-gated proxies are evidence for comparing movement, not identity. Comparisons must declare and match their throw protocol; standing-power-position, glide, and rotational attempts are analyzed separately. The athlete 004 video `VID20260523175157` was identified by the user as a glide throw, so its outputs from the standing-only pipeline must not be used as a standing-throw comparison.
