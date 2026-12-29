import { useEffect, useState, type FormEvent } from 'react'

type Timing = {
  status: string
  limitations: string
  intervals: Array<{
    from_order_index: number
    to_order_index: number
    from_event: string
    to_event: string
    quality_status: string
    frame_interval: [number, number] | null
    nominal_seconds_interval: [number, number] | null
  }>
}

type PoseSummary = { status: string; reason: string; frame_count: number; pose_detected_frames: number; csv_integrity_verified?: boolean;
  projected_knee_angles: Record<string, { status: string; sample_count: number | null; range_deg: [number, number] | null;
    minimum_frame?: number | null; maximum_frame?: number | null; longest_contiguous_frames?: number | null }> }
type MotionSummary = { region_label: string; reason: string; candidate_ranges: Array<[number, number]>;
  candidate_details?: Array<{ peak_frame: number; peak_changed_fraction: number }>; truncated: boolean }
type ExitReview = { quality_status: string; reason: string; checks: Array<{ outcome: string; reason: string | null; frames: Array<{ start_frame: number; end_frame: number }> }> }

type ReviewProtocol = {
  id: string
  display_label: string
  supported_contexts: Array<'competition' | 'training'>
}

type PhaseOutcome = 'unrecorded' | 'visible' | 'ambiguous' | 'not_visible' | 'not_observed'

type PhaseAnnotation = {
  phase: string
  outcome: PhaseOutcome
  frame_start: string
  frame_end: string
  note: string
}

type EventAnnotation = {
  event_name: string
  phase: string
  outcome: Exclude<PhaseOutcome, 'unrecorded'>
  frame_start: string
  frame_end: string
  confidence: string
  note: string
}

type QueueEntry = {
  entry_id: string
  status: string
  frame_count: number
  attempt_context?: 'competition' | 'training' | null
  technique_protocol_id?: string | null
  technique_label?: string | null
  review_protocols: ReviewProtocol[]
  phase_labels: string[]
  technique_review_available: boolean
}

const OUTCOMES: PhaseOutcome[] = [
  'unrecorded', 'visible', 'ambiguous', 'not_visible', 'not_observed',
]

function frameValue(value: string) {
  return value === '' ? null : Number(value)
}

export default function TechniqueReviewForm({
  entry,
  selectedFrame,
  onCreated,
}: {
  entry: QueueEntry
  selectedFrame: number | null
  onCreated: () => void
}) {
  const [protocolId, setProtocolId] = useState(
    entry.technique_protocol_id ?? entry.review_protocols[0]?.id ?? '',
  )
  const [context, setContext] = useState(entry.attempt_context ?? '')
  const [cameraId, setCameraId] = useState('')
  const [recovery, setRecovery] = useState('unknown')
  const [variant, setVariant] = useState('')
  const [phases, setPhases] = useState<PhaseAnnotation[]>(() =>
    entry.phase_labels.map((phase) => ({
      phase, outcome: 'unrecorded', frame_start: '', frame_end: '', note: '',
    })),
  )
  const [events, setEvents] = useState<EventAnnotation[]>([])
  const [seatType, setSeatType] = useState('')
  const [seatOrientation, setSeatOrientation] = useState('')
  const [stationaryOutcome, setStationaryOutcome] = useState('')
  const [seatContactOutcome, setSeatContactOutcome] = useState('')
  const [seatNote, setSeatNote] = useState('')
  const [barPresent, setBarPresent] = useState('')
  const [barSupport, setBarSupport] = useState('')
  const [barDescription, setBarDescription] = useState('')
  const [inspectionReference, setInspectionReference] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)
  const [busy, setBusy] = useState(false)
  const [timing, setTiming] = useState<Timing | null>(null)
  const [poseSummary, setPoseSummary] = useState<PoseSummary | null>(null)
  const [poseRunning, setPoseRunning] = useState(entry.status === 'processing')
  const [poseError, setPoseError] = useState<string | null>(null)
  const [motion, setMotion] = useState<MotionSummary | null>(null)
  const [motionRunning, setMotionRunning] = useState(entry.status === 'processing_rule')
  const [motionError, setMotionError] = useState<string | null>(null)
  const [regionLabel, setRegionLabel] = useState('stopboard')
  const [bounds, setBounds] = useState({ left: '0', top: '0', right: '1', bottom: '1' })
  const [cameraStatic, setCameraStatic] = useState(false)
  const [exitReview, setExitReview] = useState<ExitReview | null>(null)
  const [exitError, setExitError] = useState<string | null>(null)
  const [exitBounds, setExitBounds] = useState({ first_exit_start: '', first_exit_end: '', ground_contact_start: '', ground_contact_end: '' })
  const [exitConfirm, setExitConfirm] = useState({ events_human_confirmed: false, uninterrupted_trial_confirmed: false, applicable_2024_confirmed: false })

  useEffect(() => {
    if (!entry.technique_review_available) return
    const controller = new AbortController()
    fetch(`/api/uploads/${entry.entry_id}/technique-review`, {
      credentials: 'include', signal: controller.signal,
    }).then((response) => response.ok ? response.json() : null)
      .then((report: { reviewed_timing?: Timing } | null) => {
        setTiming(report?.reviewed_timing ?? null)
      }).catch(() => {})
    return () => controller.abort()
  }, [entry.entry_id, entry.technique_review_available])

  useEffect(() => {
    if (!entry.technique_review_available) return
    let active = true
    async function loadPose() {
      try {
        const response = await fetch(`/api/uploads/${entry.entry_id}/pose-candidates`, { credentials: 'include' })
        if (response.ok) {
          const summary: PoseSummary = await response.json()
          if (active && (!poseRunning || summary.csv_integrity_verified)) { setPoseSummary(summary); setPoseRunning(false) }
        } else if (response.status === 409 && active) {
          const body: { detail?: string } = await response.json()
          setPoseRunning(false)
          setPoseError(body.detail ?? 'Pose extraction failed')
        }
      } catch { /* The summary may not exist until the background run completes. */ }
    }
    void loadPose()
    const timer = poseRunning ? window.setInterval(() => void loadPose(), 5000) : undefined
    return () => { active = false; if (timer !== undefined) window.clearInterval(timer) }
  }, [entry.entry_id, entry.technique_review_available, poseRunning])

  async function startPose() {
    setPoseError(null)
    try {
      const response = await fetch(`/api/uploads/${entry.entry_id}/pose-candidates`, {
        method: 'POST', credentials: 'include',
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? 'Could not start pose extraction')
      }
      setPoseRunning(true)
      onCreated()
    } catch (reason) {
      setPoseError(reason instanceof Error ? reason.message : 'Could not start pose extraction')
    }
  }

  useEffect(() => {
    if (!entry.technique_review_available) return
    let active = true
    async function loadMotion() {
      try {
        const response = await fetch(`/api/uploads/${entry.entry_id}/rule-motion`, { credentials: 'include' })
        if (response.ok) {
          const result: MotionSummary = await response.json()
          if (active) { setMotion(result); setMotionRunning(false) }
        } else if (response.status === 409 && active) {
          setMotionRunning(false)
          setMotionError('Motion analysis failed or its source changed. Create a new review packet to retry.')
        }
      } catch { /* Retry while the background task is running. */ }
    }
    void loadMotion()
    const timer = motionRunning ? window.setInterval(() => void loadMotion(), 5000) : undefined
    return () => { active = false; if (timer !== undefined) window.clearInterval(timer) }
  }, [entry.entry_id, entry.technique_review_available, motionRunning])

  async function startMotion() {
    setMotionError(null)
    try {
      const response = await fetch(`/api/uploads/${entry.entry_id}/rule-motion`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ region_label: regionLabel, camera_static_confirmed: cameraStatic,
          left: Number(bounds.left), top: Number(bounds.top), right: Number(bounds.right), bottom: Number(bounds.bottom) }),
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? 'Could not start motion search')
      }
      setMotionRunning(true)
      onCreated()
    } catch (reason) {
      setMotionError(reason instanceof Error ? reason.message : 'Could not start motion search')
    }
  }

  useEffect(() => {
    if (!entry.technique_review_available) return
    const controller = new AbortController()
    fetch(`/api/uploads/${entry.entry_id}/exit-timing-review`, { credentials: 'include', signal: controller.signal })
      .then((response) => response.ok ? response.json() : null)
      .then((result: ExitReview | null) => setExitReview(result))
      .catch(() => {})
    return () => controller.abort()
  }, [entry.entry_id, entry.technique_review_available])

  async function reviewExitTiming() {
    setExitError(null)
    if (Object.values(exitBounds).some((value) => value === '')) {
      setExitError('Enter both frame bounds for each event.')
      return
    }
    try {
      const response = await fetch(`/api/uploads/${entry.entry_id}/exit-timing-review`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...Object.fromEntries(Object.entries(exitBounds).map(([key, value]) => [key, Number(value)])), ...exitConfirm }),
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? 'Could not create exit timing review')
      }
      setExitReview(await response.json() as ExitReview)
    } catch (reason) {
      setExitError(reason instanceof Error ? reason.message : 'Could not create exit timing review')
    }
  }

  const selectedProtocol = entry.review_protocols.find(({ id }) => id === protocolId)
  const isSeated = entry.review_protocols.some(({ id }) => id === protocolId && id.startsWith('seated_put'))
  const requiresSeatEvidence = (value: string) =>
    value === 'ambiguous' || value === 'not_visible' || value === 'not_observed'

  function setPhaseBound(index: number, bound: 'frame_start' | 'frame_end') {
    if (selectedFrame === null) return
    setPhases((current) => current.map((phase, phaseIndex) =>
      phaseIndex === index ? { ...phase, [bound]: String(selectedFrame) } : phase,
    ))
  }

  function setEventBound(index: number, bound: 'frame_start' | 'frame_end') {
    if (selectedFrame === null) return
    setEvents((current) => current.map((item, itemIndex) =>
      itemIndex === index ? { ...item, [bound]: String(selectedFrame) } : item,
    ))
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setSuccess(false)
    try {
      const visiblePhaseCoverage = phases
        .filter((phase) => phase.outcome !== 'unrecorded')
        .map((phase) => ({
          phase: phase.phase,
          outcome: phase.outcome,
          frame_start: ['visible', 'ambiguous'].includes(phase.outcome)
            ? frameValue(phase.frame_start) : null,
          frame_end: ['visible', 'ambiguous'].includes(phase.outcome)
            ? frameValue(phase.frame_end) : null,
          note: phase.note,
        }))
      const evidence = {
        protocol_id: protocolId,
        context,
        camera_id: cameraId.trim(),
        recovery,
        variant: variant.trim() || null,
        visible_phase_coverage: visiblePhaseCoverage,
        events: events.map((item, index) => ({
          order_index: index,
          event_name: item.event_name.trim(),
          phase: item.phase.trim(),
          outcome: item.outcome,
          frame_start: ['visible', 'ambiguous'].includes(item.outcome)
            ? frameValue(item.frame_start) : null,
          frame_end: ['visible', 'ambiguous'].includes(item.outcome)
            ? frameValue(item.frame_end) : null,
          confidence: item.confidence === '' ? null : Number(item.confidence),
          note: item.note,
        })),
        seated_setup: isSeated ? {
          seat_type: seatType.trim() || null,
          orientation: seatOrientation,
          stationary_at_start: stationaryOutcome,
          seat_contact_through_landing: seatContactOutcome,
          note: seatNote,
        } : null,
        holding_bar: isSeated ? {
          present: barPresent === 'unknown' ? null : barPresent === '' ? null : barPresent === 'true',
          used_for_support: barSupport === 'unknown' ? null : barSupport === '' ? null : barSupport === 'true',
          description: barDescription,
          inspection_reference: inspectionReference.trim() || null,
        } : null,
        landmarks: [],
      }
      const response = await fetch(`/api/uploads/${entry.entry_id}/technique-review`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(evidence),
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? `Could not create review packet (${response.status})`)
      }
      const result: { report?: { reviewed_timing?: Timing } } = await response.json()
      setTiming(result.report?.reviewed_timing ?? null)
      setPoseSummary(null)
      setMotion(null)
      setExitReview(null)
      setSuccess(true)
      onCreated()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create review packet')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel technique-review-panel">
      <h3>Human-reviewed evidence · review-only packet</h3>
      <p className="muted">
        Confirm the protocol and annotate only what a reviewer can see. Unrecorded phases remain
        unrecorded. Timing uses reviewed event ranges and is not automatic event detection.
      </p>
      {entry.technique_review_available && (
        <p><a href={`/api/uploads/${entry.entry_id}/technique-review`} target="_blank" rel="noreferrer">
          Open latest review packet (JSON)
        </a></p>
      )}
      {entry.technique_review_available && (
        <div>
          <button type="button" onClick={() => void startPose()} disabled={poseRunning || motionRunning || !!poseSummary?.csv_integrity_verified}>
            {poseRunning ? 'Extracting pose candidates…' : poseSummary ? 'Upgrade pose analysis' : 'Extract experimental pose candidates'}
          </button>
          {poseError && <p className="error" role="alert">{poseError}</p>}
          {poseSummary && <p>{poseSummary.pose_detected_frames} of {poseSummary.frame_count} frames had a pose candidate. {poseSummary.reason}</p>}
          {poseSummary && Object.entries(poseSummary.projected_knee_angles).map(([side, result]) => (
            <p key={side}>{side} knee image-plane angle: {' '}
              {result.range_deg ? `${result.range_deg[0].toFixed(1)}–${result.range_deg[1].toFixed(1)}° (${result.sample_count} frames; unvalidated projection)` : 'insufficient evidence'}
              {result.minimum_frame != null && result.maximum_frame != null && <> ·{' '}
                <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${result.minimum_frame}`} target="_blank" rel="noreferrer">minimum frame</a>{' · '}
                <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${result.maximum_frame}`} target="_blank" rel="noreferrer">maximum frame</a>{' · '}
                longest uninterrupted series: {result.longest_contiguous_frames} frames</>}
            </p>
          ))}
        </div>
      )}
      {entry.technique_review_available && (
        <div className="panel">
          <h4>Rule evidence: motion candidates</h4>
          <p className="muted">Enter a visible region as fractions of image width and height (0–1). Motion alone cannot prove contact.</p>
          <label>Region <select value={regionLabel} onChange={(event) => setRegionLabel(event.target.value)}>
            <option value="stopboard">Stopboard</option><option value="circle_boundary">Circle boundary</option><option value="landing_area">Landing area</option>
          </select></label>
          {(['left', 'top', 'right', 'bottom'] as const).map((key) => (
            <label key={key}>{key} <input type="number" min="0" max="1" step="0.01" value={bounds[key]}
              onChange={(event) => setBounds((old) => ({ ...old, [key]: event.target.value }))} /></label>
          ))}
          <label><input type="checkbox" checked={cameraStatic} onChange={(event) => setCameraStatic(event.target.checked)} /> I confirmed the camera is fixed.</label>
          <button type="button" onClick={() => void startMotion()} disabled={!cameraStatic || poseRunning || motionRunning || !!motion}>
            {motionRunning ? 'Searching for motion…' : 'Find motion candidates'}
          </button>
          {motionError && <p className="error" role="alert">{motionError}</p>}
          {motion && <><p>{motion.reason}</p>{motion.truncated && <p>Only the first 100 intervals are shown.</p>}
            {motion.candidate_ranges.length === 0 && <p>No motion candidates found; evidence remains insufficient.</p>}
            {motion.candidate_ranges.map(([start, end], index) => <p key={`${start}-${end}`}>
              Frames {start}–{end}: <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${start}`} target="_blank" rel="noreferrer">open first frame</a>{' · '}
              <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${end}`} target="_blank" rel="noreferrer">open last frame</a>
              {motion.candidate_details?.[index] && <> · <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${motion.candidate_details[index].peak_frame}`} target="_blank" rel="noreferrer">peak visual change</a>{' '}
                ({(100 * motion.candidate_details[index].peak_changed_fraction).toFixed(1)}% of region; not a contact confidence)</>}
            </p>)}
          </>}
        </div>
      )}
      {entry.technique_review_available && (
        <div className="panel">
          <h4>Review exit and landing order</h4>
          <p className="muted">Mark first exit contact and first shot-ground contact. The 2024 World Athletics rule must be confirmed applicable; seated or para competitions may use different rules.</p>
          {(['first_exit_start', 'first_exit_end', 'ground_contact_start', 'ground_contact_end'] as const).map((key) => (
            <label key={key}>{key.replaceAll('_', ' ')} <input type="number" min="0" max={entry.frame_count - 1} value={exitBounds[key]}
              onChange={(event) => setExitBounds((old) => ({ ...old, [key]: event.target.value }))} /></label>
          ))}
          {([
            ['events_human_confirmed', 'I confirmed both first-contact events in the footage.'],
            ['uninterrupted_trial_confirmed', 'I confirmed this was not an interrupted trial.'],
            ['applicable_2024_confirmed', 'I confirmed the 2024 World Athletics rule applies to this competition.'],
          ] as const).map(([key, label]) => <label key={key}><input type="checkbox" checked={exitConfirm[key]}
            onChange={(event) => setExitConfirm((old) => ({ ...old, [key]: event.target.checked }))} /> {label}</label>)}
          <button type="button" onClick={() => void reviewExitTiming()} disabled={poseRunning || motionRunning || !!exitReview}>Review event order</button>
          {exitError && <p className="error" role="alert">{exitError}</p>}
          {exitReview && <><p>{exitReview.reason}</p>{exitReview.checks.map((check, index) => <div key={index}>
            <p>{check.outcome.replaceAll('_', ' ')}: {check.reason}</p>
            {check.frames.map((frame, frameIndex) => <p key={frameIndex}>Frames {frame.start_frame}–{frame.end_frame}: {' '}
              <a href={`/api/uploads/${entry.entry_id}/frame?frame_index=${frame.start_frame}`} target="_blank" rel="noreferrer">open first frame</a></p>)}
          </div>)}</>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {success && (
        <p className="success" role="status">
          Review packet and qualified timing summary created.
        </p>
      )}
      {timing && (
        <div className="panel">
          <h4>Reviewed event timing</h4>
          <p className="muted">{timing.limitations}</p>
          {timing.intervals.length === 0 && <p>Mark at least two events to compare timing.</p>}
          {timing.intervals.map((interval) => (
            <p key={`${interval.from_order_index}-${interval.to_order_index}`}>
              {interval.from_event} → {interval.to_event}:{' '}
              {interval.quality_status === 'qualified' && interval.frame_interval && interval.nominal_seconds_interval
                ? `${interval.frame_interval[0]}–${interval.frame_interval[1]} frames (${interval.nominal_seconds_interval[0].toFixed(3)}–${interval.nominal_seconds_interval[1].toFixed(3)} s nominal)`
                : 'insufficient evidence'}
            </p>
          ))}
        </div>
      )}
      <form className="review-form technique-evidence-form" onSubmit={(event) => void submit(event)}>
        <div className="workflow-form">
          <label>
            Coach-confirmed protocol
            <select
              value={protocolId}
              onChange={(event) => {
                setProtocolId(event.target.value)
                setContext('')
              }}
              required
            >
              {entry.review_protocols.map((protocol) => (
                <option key={protocol.id} value={protocol.id}>{protocol.display_label}</option>
              ))}
            </select>
          </label>
          <label>
            Attempt context
            <select value={context} onChange={(event) => setContext(event.target.value)} required>
              <option value="" disabled>Select confirmed context</option>
              {(selectedProtocol?.supported_contexts ?? []).map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            Camera ID
            <input
              value={cameraId}
              onChange={(event) => setCameraId(event.target.value)}
              maxLength={100}
              placeholder="e.g. camera-1"
              required
            />
          </label>
          <label>
            Recovery
            <select value={recovery} onChange={(event) => setRecovery(event.target.value)} required>
              <option value="unknown">Unknown / not assessed</option>
              <option value="reverse">Reverse</option>
              <option value="non_reverse">Non-reverse</option>
            </select>
          </label>
          <label>
            Descriptive variant (optional)
            <input value={variant} onChange={(event) => setVariant(event.target.value)} maxLength={200} />
          </label>
        </div>

        <fieldset className="evidence-fieldset">
          <legend>Phase visibility</legend>
          <p className="field-help">
            Frame ranges are inclusive. Scrub the preview, select a frame, then use it to set a
            start or end bound. Leave unreviewed phases unrecorded.
          </p>
          {phases.map((phase, index) => (
            <div className="evidence-row" key={phase.phase}>
              <strong>{phase.phase.replaceAll('_', ' ')}</strong>
              <label>
                Outcome
                <select
                  value={phase.outcome}
                  onChange={(event) => setPhases((current) => current.map((item, itemIndex) =>
                    itemIndex === index
                      ? { ...item, outcome: event.target.value as PhaseOutcome }
                      : item,
                  ))}
                >
                  {OUTCOMES.map((outcome) => <option key={outcome} value={outcome}>{outcome.replaceAll('_', ' ')}</option>)}
                </select>
              </label>
              {['visible', 'ambiguous'].includes(phase.outcome) && (
                <>
                  <label>
                    Start frame
                    <input type="number" min="0" max={entry.frame_count - 1} value={phase.frame_start} onChange={(event) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, frame_start: event.target.value } : item))} required />
                    <button className="chip frame-bound-button" type="button" disabled={selectedFrame === null} onClick={() => setPhaseBound(index, 'frame_start')}>Set to {selectedFrame ?? 'selected frame'}</button>
                  </label>
                  <label>
                    End frame
                    <input type="number" min="0" max={entry.frame_count - 1} value={phase.frame_end} onChange={(event) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, frame_end: event.target.value } : item))} required />
                    <button className="chip frame-bound-button" type="button" disabled={selectedFrame === null} onClick={() => setPhaseBound(index, 'frame_end')}>Set to {selectedFrame ?? 'selected frame'}</button>
                  </label>
                </>
              )}
              {requiresSeatEvidence(phase.outcome) && (
                <label>Reason<input value={phase.note} onChange={(event) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, note: event.target.value } : item))} required /></label>
              )}
            </div>
          ))}
        </fieldset>

        <fieldset className="evidence-fieldset">
          <legend>Reviewed events</legend>
          <p className="field-help">Add only events a human has reviewed. No sequence is inferred.</p>
          {events.map((item, index) => (
            <div className="evidence-event" key={index}>
              <label>Event<input value={item.event_name} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, event_name: event.target.value } : row))} required /></label>
              <label>Phase<input value={item.phase} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, phase: event.target.value } : row))} required /></label>
              <label>Outcome<select value={item.outcome} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, outcome: event.target.value as EventAnnotation['outcome'] } : row))}>{OUTCOMES.filter((outcome) => outcome !== 'unrecorded').map((outcome) => <option key={outcome} value={outcome}>{outcome.replaceAll('_', ' ')}</option>)}</select></label>
              {['visible', 'ambiguous'].includes(item.outcome) && (
                <>
                  <label>
                    Start frame
                    <input type="number" min="0" max={entry.frame_count - 1} value={item.frame_start} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, frame_start: event.target.value } : row))} required />
                    <button className="chip frame-bound-button" type="button" disabled={selectedFrame === null} onClick={() => setEventBound(index, 'frame_start')}>Set to {selectedFrame ?? 'selected frame'}</button>
                  </label>
                  <label>
                    End frame
                    <input type="number" min="0" max={entry.frame_count - 1} value={item.frame_end} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, frame_end: event.target.value } : row))} required />
                    <button className="chip frame-bound-button" type="button" disabled={selectedFrame === null} onClick={() => setEventBound(index, 'frame_end')}>Set to {selectedFrame ?? 'selected frame'}</button>
                  </label>
                </>
              )}
              <label>Confidence (0–1, optional)<input type="number" min="0" max="1" step="0.01" value={item.confidence} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, confidence: event.target.value } : row))} /></label>
              {item.outcome !== 'visible' && (
                <label>Reviewer note<input value={item.note} onChange={(event) => setEvents((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, note: event.target.value } : row))} required /></label>
              )}
              <button className="danger-button" type="button" onClick={() => setEvents((current) => current.filter((_, rowIndex) => rowIndex !== index))}>Remove event</button>
            </div>
          ))}
          <button
            className="chip"
            type="button"
            onClick={() => setEvents((current) => [...current, {
              event_name: '', phase: '', outcome: 'visible',
              frame_start: '', frame_end: '', confidence: '', note: '',
            }])}
          >
            Add reviewed event
          </button>
        </fieldset>

        {isSeated && (
          <fieldset className="evidence-fieldset">
            <legend>Seated setup and holding-bar evidence</legend>
            <div className="workflow-form">
              <label>Seat type<input value={seatType} onChange={(event) => setSeatType(event.target.value)} placeholder="Optional" /></label>
              <label>Seat orientation<select value={seatOrientation} onChange={(event) => setSeatOrientation(event.target.value)} required><option value="" disabled>Select orientation</option><option value="front">Front</option><option value="side">Side</option><option value="unknown">Unknown</option></select></label>
              <label>Stationary at start<select value={stationaryOutcome} onChange={(event) => setStationaryOutcome(event.target.value)} required><option value="" disabled>Select reviewed outcome</option>{OUTCOMES.filter((outcome) => outcome !== 'unrecorded').map((outcome) => <option key={outcome} value={outcome}>{outcome.replaceAll('_', ' ')}</option>)}</select></label>
              <label>Seat contact through landing<select value={seatContactOutcome} onChange={(event) => setSeatContactOutcome(event.target.value)} required><option value="" disabled>Select reviewed outcome</option>{OUTCOMES.filter((outcome) => outcome !== 'unrecorded').map((outcome) => <option key={outcome} value={outcome}>{outcome.replaceAll('_', ' ')}</option>)}</select></label>
              <label>Holding bar present<select value={barPresent} onChange={(event) => setBarPresent(event.target.value)} required><option value="" disabled>Select reviewed evidence</option><option value="true">Yes</option><option value="false">No</option><option value="unknown">Unknown</option></select></label>
              <label>Bar used for support<select value={barSupport} onChange={(event) => setBarSupport(event.target.value)} required><option value="" disabled>Select reviewed evidence</option><option value="true">Yes</option><option value="false">No</option><option value="unknown">Unknown</option></select></label>
              <label>Bar description<input value={barDescription} onChange={(event) => setBarDescription(event.target.value)} /></label>
              <label>Inspection reference (optional)<input value={inspectionReference} onChange={(event) => setInspectionReference(event.target.value)} /></label>
            </div>
            {(requiresSeatEvidence(stationaryOutcome) || requiresSeatEvidence(seatContactOutcome)) && (
              <label>Reason for ambiguous or absent evidence<input value={seatNote} onChange={(event) => setSeatNote(event.target.value)} required /></label>
            )}
          </fieldset>
        )}
        {isSeated && selectedProtocol?.id !== 'seated_put' && (
          <p className="field-help">
            Holding-bar presence must match the selected with-bar or without-bar protocol.
          </p>
        )}
        <button className="primary" type="submit" disabled={busy}>
          {busy ? 'Validating and creating packet…' : 'Create review-only packet'}
        </button>
      </form>
    </section>
  )
}
