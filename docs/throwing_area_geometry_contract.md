# Throwing-area geometry contract

`configs/throwing_area_geometry.schema.json` defines the version-1 local record
for one recording. Save it as
`data\athletes\<athlete>\<session>\<technique>\<attempt>\processed\throwing_area_geometry.json`.
Athlete-specific data is local-only; do not commit or share the record. The
`recording_id` must identify the recording that was surveyed.

The record expresses a right-handed local world frame in meters and contains the
circle boundary, stopboard surfaces, a transverse line, and two sector boundary
rays sharing an origin. The stopboard is represented by exactly three named
regions: `inner_face`, `top_surface`, and `outer_face`. Each has its own
`confirmed`, `uncertain`, or `missing` state. A confirmed region contains an
ordered `vertices_xyz_m` polygon; its points must be finite, three-dimensional,
non-degenerate, and coplanar. An uncertain or missing region has `null` geometry
and blocks measurement readiness. XY-only ground footprints cannot encode these
physical contact surfaces and are rejected.
The planar check allows only a floating-point tolerance of `1e-9` times the
polygon's coordinate extent (with a 1 m minimum scale); this numeric guard is not
a physical uncertainty estimate, which must still be recorded separately.

The circle boundary, transverse line, and sector rays remain explicit `x,y`
world-frame geometry in meters. This contract does not infer a world frame from
camera direction, image pixels, pose, or video; there is no image-to-world
transform or computer-vision detector.

Every geometry component has a `confirmed`, `uncertain`, or `missing` status.
Only confirmed components may carry geometry; all other component geometry must
be `null`. The overall geometry status, calibration status, provenance, and
uncertainties are recorded independently. Missing/uncertain geometry, unvalidated
calibration, unconfirmed provenance, or missing uncertainty keeps measurement
readiness blocked. A ready result only indicates that declared inputs pass this
contract; it does not certify survey accuracy or a measurement method.

`shotput_mlops.throwing_area_geometry.validate_throwing_area_geometry` is the
dependency-free structural and readiness validator. It raises `ValueError` for
unsupported fields/states, missing or duplicate named stopboard regions,
malformed, degenerate, self-intersecting, or non-planar shapes, invalid
dimensions, non-finite numbers, and invalid confirmation metadata. Valid but
incomplete records return `measurement_ready: false` with explicit blockers.
`load_throwing_area_geometry(recording_root)` loads the conventional processed
path and rejects traversal, absolute paths, and symlinks that resolve outside
the recording directory. Paths and provenance references are not used to derive
geometry.

The schema documents JSON structure; use the Python validator for finite-number,
polygon, path-containment, and readiness checks. This record is a local metadata
contract only and is not currently consumed by a measurement or dashboard API.
