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

## Documented survey workflow

1. Identify the recording and the actual throwing area. Keep the survey and
   calibration references with that recording locally. Select and document a
   right-handed frame: for example, origin at the circle centre at ground level,
   positive Y toward the sector, positive Z up, and positive X to complete the
   right-handed frame. Record the actual axis descriptions; do not assume that
   the camera view defines this frame.
2. Survey the circle centre and inner boundary radius in metres. Survey the
   transverse reference used for exit checks, and the **inner edges** of the
   sector markings, including their common origin and the two outward directions.
   Confirm which edition and competition context apply; the geometry contract
   validates structure, not regulatory conformity.
3. Survey visible portions of the inner, top, and outer stopboard surfaces as
   separate ordered planar XYZ polygons. Record a surface as uncertain or missing
   when it cannot be surveyed or represented adequately by one planar polygon;
   a curved face must not be silently flattened and treated as exact. Do not
   infer physical contact from a projected overlap.
4. Validate the world-frame calibration against independent surveyed control
   points and document the method, reference and timestamp. A survey of geometry
   alone does not calibrate cameras or synchronise multiple views. Quantify and
   record boundary-position and calibration uncertainty in metres. Preserve
   uncertainty or missing status where validation or an estimate is unavailable.
5. Record source and human confirmation, validate the resulting JSON using
   `validate_throwing_area_geometry`, and inspect its blockers. Readiness means
   only that required declarations are structurally complete; it is not proof
   of calibration accuracy, camera coverage, or fitness for adjudication. Keep
   the completed record under the local attempt directory.
