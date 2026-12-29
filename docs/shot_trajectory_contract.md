# Reviewed shot trajectory and landing estimate

`shotput_mlops.shot_trajectory.estimate_shot_trajectory` summarizes reviewed,
calibrated 3D observations and a separately reviewed first ground-contact point.
It does not detect contact, reconstruct 3D from images, fill gaps, or extrapolate
an unobserved landing. These inputs must be established by an appropriate
calibration, tracking, and review procedure before calling it.

The input is a version 1 mapping with `attempt_id`, `coordinate_frame`,
`frame_rate_hz`, `calibration_status`, `geometry_status`, `track_status`,
`first_contact_status`, `circle_center_xy_m`, `circle_radius_m`,
`geometry_horizontal_error_bound_m`, `landing_horizontal_error_bound_m`,
`first_contact_frame`, `contact_evidence_frames`, `first_contact_xy_m`, and
`observations`. Each observation has `frame_index`, `position_m` (x, y, z),
`confidence`, and `visible`. Frames are zero-based; coordinates are metres in
the same named throwing-area frame, with x and y on the horizontal plane.
The time base is a known constant frame rate. Contact evidence is a list of
source frame indices and must include the contact frame; these references do not
themselves verify visibility or contact. Confidence is an input quality score,
not a probability of correctness. Points below 0.8 or not visible are omitted.

The caller must supply defensible conservative bounds in metres: the geometry
bound covers the combined horizontal circle-centre and radius errors, and the
landing bound covers the horizontal contact-point error, including calibration,
perspective, resolution and review uncertainty. They are added to bound distance
error; this is not a statistical confidence interval. The method reports
`insufficient_evidence` when calibration or geometry is not validated, tracking
or contact is not reviewed, too few qualified pre-contact points exist, or the
error bounds do not place the landing outside the circle. Missing or malformed
required numerical inputs raise `ValueError`.

The output trajectory contains only the observed qualified points, with gaps
preserved. Estimated distance is the horizontal distance from circle centre to
the reviewed contact point minus the circle radius. It is an approximate geometric
estimate: the location of the mark, implement dimensions, official equipment,
measurement procedure and competition rules are not verified. It is never
represented as an official result. No representative real-world validation data
is bundled with this contract.

For dashboard review, write the estimator's complete JSON output as
`<artifact_stem>_shot_trajectory.json` in the attempt's processed directory
and include that file's project-relative path in the current pipeline
manifest's `outputs`. The dashboard reads only the listed artifact, checks
attempt identity and review/calibration status, and displays the distance,
error interval and contact frame. It does not expose the track coordinates or
source video. Artifact creation and manifest registration are not automated by
this prototype; neither a displayed estimate nor a frame number proves the
underlying evidence is valid.
