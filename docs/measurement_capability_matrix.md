# Shot-put measurement capability matrix

This matrix is the gate for measurements displayed by the current standing-throw
workflow. A camera label describes the recording direction; it does not prove that
the relevant joint or segment plane is aligned with the image plane.

## Status meanings

- **Available**: the recording directly supports the reported observation, subject
  to its per-frame visibility checks.
- **Qualified**: a 2D projection or proxy is available, but must be labeled with its
  image-space meaning and limitations.
- **Insufficient evidence**: required view, visibility, calibration, timing, or
  validation evidence is missing or fails a declared quality check.
- **Unavailable**: the required measurement method or sensor data is not present.

Unknown and oblique views remain unknown and oblique. They are never promoted to a
side, front, or rear view based on pose outputs.

## Single-camera recordings

| Output | Side | Front | Rear | Oblique | Unknown | Requirements and limits |
|---|---|---|---|---|---|---|
| Pose landmarks | Available as 2D image coordinates | Available as 2D image coordinates | Available as 2D image coordinates | Available as 2D image coordinates | Available as 2D image coordinates | Per-landmark detector confidence and visibility; no depth claim. |
| Knee angles | Qualified 2D projected angles only | Qualified 2D projected angles only | Qualified 2D projected angles only | Insufficient for anatomical flexion interpretation; a raw projection may be retained | Insufficient for anatomical flexion interpretation; a raw projection may be retained | Landmark visibility, camera projection, and limb-plane alignment must be reviewed. No 3D knee angle from one view. |
| Hip-pivot proxies | Qualified image-plane proxy | Qualified image-plane proxy | Qualified image-plane proxy | Insufficient for anatomical rotation; retain only as an explicitly labeled proxy | Insufficient for anatomical rotation; retain only as an explicitly labeled proxy | Existing hip-span and visibility checks still apply; a proxy is not pelvis rotation. |
| Shoulder–pelvis separation | Qualified 2D projected axis difference | Qualified 2D projected axis difference | Qualified 2D projected axis difference | Insufficient for anatomical twist; retain only as an explicitly labeled projection | Insufficient for anatomical twist; retain only as an explicitly labeled projection | Requires quality-qualified shoulder and pelvis axes. Never label as 3D trunk twist. |
| Segment kinematics | Unavailable as 3D anatomical kinematics | Unavailable as 3D anatomical kinematics | Unavailable as 3D anatomical kinematics | Unavailable as 3D anatomical kinematics | Unavailable as 3D anatomical kinematics | Existing landmark speeds are normalized image motion, not physical speed, velocity, acceleration, force, or torque. |
| Release event | Available only when human-confirmed or explicitly reviewed | Same | Same | Same | Same | A release frame is not a release-speed or release-angle estimate. |
| Release position, speed, and trajectory | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable | Requires reliable shot tracking, calibrated scale/geometry, frame timing, and uncertainty estimates. |
| Rule evidence | Qualified visual evidence only | Qualified visual evidence only | Qualified visual evidence only | Qualified visual evidence only | Insufficient where coverage is not demonstrated | Perspective overlap is not proof of contact; findings require frame evidence and human adjudication. |
| 3D pose | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable | A single view cannot provide validated 3D reconstruction, regardless of camera label. |

For the current API and reports, computed one-camera angles and image-motion signals
are returned as **qualified** projections only when the camera view is human-confirmed
as side, front, or rear. Oblique, unknown, and unconfirmed (`visual_estimate` or
unrecorded) views return **insufficient evidence** with the raw values retained for
review. The standing-throw pipeline will not analyze an attempt until its camera view
and view source are recorded at ingestion; no automatic view classifier is used. A review profile's
`excluded_signals` overrides that status and suppresses the signal. This preserves
raw review evidence without presenting it as an anatomical measurement.

## Synchronized multi-camera recordings

| Output | Capability | Minimum evidence |
|---|---|---|
| 2D landmarks per camera | Available per camera | Frame index, image dimensions, and per-landmark confidence. |
| Triangulated 3D landmark | Conditionally estimable | At least two distinct views; validated intrinsics/extrinsics and coordinate conventions; synchronized frame timestamps; confidence and reprojection checks. |
| 3D segment angles and kinematics | Not yet validated | Validated 3D landmarks over time, adequate sampling, documented filtering/coordinate conventions, and representative shot-put validation. |
| Physical release parameters | Unavailable until separately validated | Reliable shot-object track, calibrated scale and field geometry, timing, and quantified uncertainty. |
| Rule decisions | Not automated | Versioned rule specification, visible geometry, evidence frames, and human adjudication. |

The multi-camera manifest records per-camera video, view and view provenance, frame
rate, image size, timestamp source, synchronization offset/uncertainty, camera
intrinsics, distortion, world-to-camera pose, and calibration status. Translation
coordinates use meters. Synchronization and calibration marked `unvalidated` or
`failed` block triangulation. Reprojection and timestamp tolerances must be declared
from validation evidence; the code has no implicit production thresholds.

The repository currently has no synchronized, calibrated multi-view shot-put
recording or independent 3D reference. Synthetic projection tests verify the
triangulation implementation only; they do not validate biomechanical accuracy on
athlete movements.
