# Instrumented kinetics and inverse-dynamics requirements

This document defines prerequisites for a future instrumented kinetics study. It
does not implement or report force, external-moment, joint-moment, or angular-
momentum estimates. A qualified biomechanics reviewer must approve the method and
coordinate conventions before implementation.

## Quantities that must remain distinct

- **External moment:** the moment of measured external forces about a declared
  reference point, including force-platform ground-reaction forces and moments
  where applicable. The result depends on the force application point, coordinate
  frame, and selected reference point.
- **Net joint moment:** a resultant internal moment estimated by inverse dynamics
  from segment motion, external forces, and segment inertial parameters. It is not
  a direct measurement of an individual muscle's force or moment.
- **Whole-body angular momentum:** an estimate assembled from segment rotational
  angular momentum and segment-centre-of-mass motion about a declared reference
  point. It is not itself a joint moment or an external moment. Any comparison
  with external moments must use consistent system boundaries, time intervals,
  reference points, and coordinate frames.

Video-only pose landmarks, projected angles, image-motion proxies, and shot
positions do not provide measured force or joint torque. Do not infer joint
moments from those outputs.

## Minimum synchronized inputs

1. **Three-dimensional motion**
   - Calibrated and validated 3D segment or landmark trajectories with units,
     coordinate frame, timestamps, sampling rate, missing-data intervals, and
     per-sample quality or uncertainty.
   - Documented filtering and differentiation methods; preserve raw data and
     filter parameters. Do not interpolate across gaps or impacts without an
     explicit, validated rule.
2. **External forces and moments**
   - Calibrated force-platform channels with units, sampling frequency, sensor
     location/orientation, and calibration provenance.
   - Ground-reaction-force vector, centre of pressure when supported, and
     platform free moment where available. Record contact-plate association,
     valid contact windows, saturation, and missing/invalid samples.
   - If other external contacts are included, identify and measure them or report
     the affected interval as insufficient evidence.
3. **Anthropometry and segment model**
   - Athlete-specific or otherwise justified segment mass, centre-of-mass, and
     inertia assumptions, with source, scaling method, units, and uncertainty.
   - Versioned segment definitions and joint coordinate conventions. State
     explicitly when values come from population averages rather than athlete-
     specific measurements.
4. **Synchronization**
   - A shared time base or documented clock transforms between motion capture,
     force platforms, and event labels.
   - Measured synchronization offset and uncertainty for every stream. The
     allowable tolerance must be selected and justified for the sampling rates
     and event timing; do not silently assume timestamps align.
5. **Reference frames and events**
   - Declared laboratory/world and segment frames, handedness, axis directions,
     origin, gravity direction, and all sensor-to-world transforms.
   - Human-reviewable contact and release timing where needed to define analysis
     intervals. A release frame alone does not establish a force or moment value.

## Processing and validation requirements

1. Validate units, calibration status, coordinate transforms, timestamps, missing
   samples, and sensor ranges before calculating outputs.
2. Synchronize streams while retaining original timestamps and reporting residual
   timing uncertainty. Avoid resampling choices that erase short contact events.
3. Compute kinematics with documented filters, boundary handling, coordinate
   conventions, and sampling-rate metadata.
4. Compute external moments from measured external loads and declared reference
   points. Estimate net joint moments only with a documented inverse-dynamics
   model and its required boundary conditions.
5. Propagate or otherwise quantify uncertainty from motion, force measurements,
   synchronization, calibration, and anthropometric assumptions.
6. Validate against independent reference procedures and sensor calibration
   checks. Report per-trial and per-interval quality; synthetic data may test
   software math but cannot validate athlete measurement accuracy.
7. Preserve provenance for raw inputs, calibration records, model/code version,
   processing parameters, exclusions, and reviewer decisions.

## Future force-data interface

A force stream associated with an attempt should provide, at minimum:

| Field | Requirement |
|---|---|
| `sensor_id` | Stable, non-identifying instrument identifier |
| `attempt_id` | Link to the attempt without embedding athlete identity |
| `data_reference` | Local relative path or controlled local data reference |
| `timestamp_source` | Clock/time-base description and timestamp units |
| `sample_rate_hz` | Measured or documented sampling frequency |
| `channels` | Channel names, units, axis conventions, and calibration references |
| `sensor_to_world_transform` | Validated position and orientation in the declared world frame |
| `calibration_status` | `validated`, `unvalidated`, or `failed`, with provenance |
| `synchronization` | Offset, uncertainty, method, and validation status relative to motion |
| `contact_intervals` | Reviewed intervals associating contacts with the sensor |
| `quality_flags` | Saturation, dropouts, invalid ranges, or other known limitations |

Use the same attempt-level privacy and local-storage controls as source recordings.
An absent channel or invalid interval must remain absent or explicitly insufficient;
it must not be filled with a success-shaped zero.

## Reporting states and limits

Each future output must identify its quantity, units, frame, reference point,
method, provenance, uncertainty, and quality status. Missing force data, unvalidated
3D motion, unresolved synchronization, unsupported anthropometry, or failed quality
checks must block the affected estimate and state why. Do not label image-space
signals as physical kinetics, present inverse-dynamics results as directly measured
joint torques, or claim that a moment alone explains technique or performance.

The repository currently has no synchronized force-platform and validated 3D
shot-put dataset. Implementation and athlete-level estimates remain blocked until
the required sensors, protocol, reviewer approval, and validation data are
available.

## Whole-body angular-momentum prototype

A whole-body estimate is formed from the sum of segment rotational angular
momentum and centre-of-mass translational angular momentum about a declared
reference point:

- `H_segment = I_segment @ omega_segment`
- `H_COM = r_COM x (m_segment @ v_COM)`
- `H_total = sum(H_segment + H_COM)`

The implementation requires validated 3D segment kinematics, a validated
anthropometric segment model, a declared world or laboratory frame, and a
declared reference point. Missing or unvalidated inputs return
`insufficient_evidence`; 2D pose, image-space angles, and hip proxies are not
accepted as 3D kinematics. These estimates are not joint torque or external moment.

The present prototype does not quantify uncertainty. It therefore reports
uncertainty as `not_quantified` and must not be presented as a measured or
review-ready athlete result. Athlete-specific validation, uncertainty propagation,
and independent review remain requirements before this output is enabled.
