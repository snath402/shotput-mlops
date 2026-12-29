import { useRef, useState, type FormEvent } from 'react'
import { useApi } from '../api'
import TechniqueReviewForm from './TechniqueReviewForm'

type QueueEntry = {
  entry_id: string
  athlete_id: string
  entry_date: string
  throw_style: string
  technique_protocol_id?: string | null
  technique_label?: string | null
  technique_family?: string | null
  attempt_context?: 'competition' | 'training' | null
  throwing_hand: string
  camera_view: string
  notes: string
  frame_count: number
  release_frame: number | null
  status: string
  error: string | null
  review_protocols: Array<{
    id: string
    display_label: string
    supported_contexts: Array<'competition' | 'training'>
  }>
  phase_labels: string[]
  technique_review_available: boolean
}

function FramePreview({
  entry,
  onUseFrame,
  heading = 'Check the release frame',
  useLabel = 'Use frame as release',
}: {
  entry: QueueEntry
  onUseFrame: (frameIndex: number) => void
  heading?: string
  useLabel?: string
}) {
  const [frameIndex, setFrameIndex] = useState(
    entry.release_frame ?? Math.floor((entry.frame_count - 1) / 2),
  )
  const [failedFrame, setFailedFrame] = useState<number | null>(null)
  const lastFrame = Math.max(0, entry.frame_count - 1)

  return (
    <section className="frame-inspector" aria-label={heading}>
      <header className="frame-inspector-heading">
        <h3>{heading}</h3>
        <span className="muted">Previewing frame {frameIndex} of {lastFrame}</span>
      </header>
      <div className="review-frame-stage">
        <img
          key={frameIndex}
          className="review-frame"
          src={`/api/uploads/${entry.entry_id}/frame?frame_index=${frameIndex}`}
          alt={`Video frame ${frameIndex}`}
          onLoad={() => {
            if (failedFrame === frameIndex) setFailedFrame(null)
          }}
          onError={() => setFailedFrame(frameIndex)}
        />
        <span className="frame-counter">Frame {frameIndex} / {lastFrame}</span>
      </div>
      {failedFrame === frameIndex && (
        <p className="error" role="alert">Could not load video frame {frameIndex}.</p>
      )}
      <div className="frame-controls">
        <button
          className="chip"
          type="button"
          disabled={frameIndex <= 0}
          onClick={() => setFrameIndex((current) => Math.max(0, current - 1))}
        >
          Previous frame
        </button>
        <input
          aria-label="Scrub video frames"
          type="range"
          min="0"
          max={lastFrame}
          value={frameIndex}
          onChange={(event) => setFrameIndex(Number(event.target.value))}
        />
        <button
          className="chip"
          type="button"
          disabled={frameIndex >= lastFrame}
          onClick={() => setFrameIndex((current) => Math.min(lastFrame, current + 1))}
        >
          Next frame
        </button>
      </div>
      <button
        className="use-frame"
        type="button"
        onClick={() => onUseFrame(frameIndex)}
      >
        {useLabel} {frameIndex}
      </button>
    </section>
  )
}

function SourceVideo({ entry }: { entry: QueueEntry }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [playbackRate, setPlaybackRate] = useState('1')

  function changePlaybackRate(value: string) {
    setPlaybackRate(value)
    if (videoRef.current) videoRef.current.playbackRate = Number(value)
  }

  return (
    <details className="source-video">
      <summary>Open source video</summary>
      <label className="playback-speed-control">
        Playback speed
        <select
          value={playbackRate}
          onChange={(event) => changePlaybackRate(event.target.value)}
        >
          <option value="0.25">0.25× (slow)</option>
          <option value="0.5">0.5× (slow)</option>
          <option value="0.75">0.75×</option>
          <option value="1">1× (normal)</option>
          <option value="1.25">1.25×</option>
          <option value="1.5">1.5×</option>
          <option value="2">2×</option>
        </select>
        <span className="field-help">Playback only; the uploaded source is unchanged.</span>
      </label>
      <video
        ref={videoRef}
        className="review-video"
        controls
        preload="metadata"
        src={`/api/log/${entry.entry_id}/video`}
        onLoadedMetadata={() => {
          if (videoRef.current) videoRef.current.playbackRate = Number(playbackRate)
        }}
      />
    </details>
  )
}

export default function ReviewQueuePage() {
  const [refreshKey, setRefreshKey] = useState(0)
  const [busyEntry, setBusyEntry] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [releaseFrames, setReleaseFrames] = useState<Record<string, string>>({})
  const [annotationFrames, setAnnotationFrames] = useState<Record<string, number>>({})
  const { data: entries, error: loadError } = useApi<QueueEntry[]>(
    `/api/review-queue?refresh=${refreshKey}`,
  )

  function refresh() {
    setRefreshKey((key) => key + 1)
  }

  async function submitReview(entry: QueueEntry, event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusyEntry(entry.entry_id)
    setActionError(null)
    const formData = new FormData(event.currentTarget)
    const releaseValue = formData.get('release_frame')
    const releaseFrame = releaseValue ? Number(releaseValue) : null
    try {
      const response = await fetch(`/api/uploads/${entry.entry_id}/review`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          camera_view: formData.get('camera_view'),
          release_frame: releaseFrame,
        }),
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? `Could not save review (${response.status})`)
      }
      refresh()
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : 'Could not save coach review')
    } finally {
      setBusyEntry(null)
    }
  }

  async function runPipeline(entry: QueueEntry) {
    setBusyEntry(entry.entry_id)
    setActionError(null)
    try {
      const response = await fetch(`/api/uploads/${entry.entry_id}/run`, {
        method: 'POST',
        credentials: 'include',
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? `Could not start analysis (${response.status})`)
      }
      refresh()
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : 'Could not start analysis')
    } finally {
      setBusyEntry(null)
    }
  }

  return (
    <>
      <header className="page-heading">
        <div>
          <h1>Coach review queue</h1>
          <p className="muted">
            Confirm standing-throw release frames or annotate human-reviewed evidence for a
            non-standing review packet.
          </p>
        </div>
        <button className="chip" type="button" onClick={() => void refresh()}>Refresh</button>
      </header>
      {loadError && <p className="error" role="alert">{loadError}</p>}
      {actionError && <p className="error" role="alert">{actionError}</p>}
      {!entries && !loadError && <p className="muted">Loading review queue…</p>}
      {entries?.length === 0 && <p className="muted">No uploads are waiting for review.</p>}
      <section className="cards review-cards">
        {(entries ?? []).map((entry) => (
          <article className="card review-card" key={entry.entry_id}>
            <header className="card-head">
              <span className="athlete">{entry.athlete_id}</span>
              <span className={`pill pill-${entry.status}`}>{entry.status.replaceAll('_', ' ')}</span>
            </header>
            <h2 className="card-title">
              {entry.entry_date} · {entry.technique_label ?? entry.throw_style.replaceAll('_', ' ')}
            </h2>
            {entry.attempt_context && (
              <p className="muted">Recorded context: {entry.attempt_context}</p>
            )}
            <p className="muted">{entry.throwing_hand} hand · {entry.frame_count} frames</p>
            {entry.notes && <p>{entry.notes}</p>}
            {entry.error && <p className="error">Pipeline error: {entry.error}</p>}
            <SourceVideo entry={entry} />
            {entry.technique_family &&
            entry.technique_family !== 'stationary' &&
            entry.review_protocols.length > 0 ? (
              <div className="review-workspace technique-review-workspace">
                <div className="review-preview-column">
                  <FramePreview
                    entry={entry}
                    heading="Inspect source frames"
                    useLabel="Select frame for annotation"
                    onUseFrame={(frameIndex) => setAnnotationFrames((current) => ({
                      ...current,
                      [entry.entry_id]: frameIndex,
                    }))}
                  />
                  {annotationFrames[entry.entry_id] !== undefined && (
                    <p className="muted" role="status">
                      Selected frame {annotationFrames[entry.entry_id]}. Use it to set a phase or
                      event frame bound.
                    </p>
                  )}
                </div>
                <aside className="technique-review-controls">
                  {['awaiting_review', 'not_supported'].includes(entry.status) && (
                    <form
                      className="review-form"
                      onSubmit={(event) => void submitReview(entry, event)}
                    >
                      <h3>Confirm camera view</h3>
                      <label>
                        Coach-confirmed camera view
                        <select name="camera_view" defaultValue={entry.camera_view || 'unknown'} required>
                          <option value="unknown">Unknown / insufficient evidence</option>
                          <option value="side">Side</option>
                          <option value="front">Front</option>
                          <option value="rear">Rear</option>
                          <option value="oblique">Oblique</option>
                        </select>
                      </label>
                      <button className="primary" type="submit" disabled={busyEntry === entry.entry_id}>
                        Save camera review
                      </button>
                    </form>
                  )}
                  {['awaiting_annotation', 'review_packet_created', 'processing', 'processing_rule'].includes(entry.status) && (
                    <TechniqueReviewForm
                      entry={entry}
                      selectedFrame={annotationFrames[entry.entry_id] ?? null}
                      onCreated={refresh}
                    />
                  )}
                </aside>
              </div>
            ) : entry.throw_style !== 'standing' ? (
              <p className="warning">
                A confirmed registered non-standing technique is required to create a review packet.
                No automatic technique measurements are currently available.
              </p>
            ) : (
            <div className="review-workspace">
              <div className="review-preview-column">
                <FramePreview
                  entry={entry}
                  onUseFrame={(frameIndex) => {
                    setReleaseFrames((current) => ({
                      ...current,
                      [entry.entry_id]: String(frameIndex),
                    }))
                  }}
                />
              </div>
              <aside className="review-controls-column">
                <form className="review-form" onSubmit={(event) => void submitReview(entry, event)}>
                  <div className="review-step">
                    <span className="review-step-number">1</span>
                    <div>
                      <h3>Camera view</h3>
                      <p className="muted">Choose the clearest view visible in the footage.</p>
                    </div>
                  </div>
                  <label>
                    Coach-confirmed camera view
                    <select name="camera_view" defaultValue={entry.camera_view || 'unknown'} required>
                      <option value="unknown">Unknown / insufficient evidence</option>
                      <option value="side">Side</option>
                      <option value="front">Front</option>
                      <option value="rear">Rear</option>
                      <option value="oblique">Oblique</option>
                    </select>
                  </label>
                  <div className="review-step">
                    <span className="review-step-number">2</span>
                    <div>
                      <h3>Release frame</h3>
                      <p className="muted">Confirm the frame where the shot leaves the hand.</p>
                    </div>
                  </div>
                  <label>
                    Human-confirmed release frame (0–{entry.frame_count - 1})
                    <input
                      name="release_frame"
                      type="number"
                      min="0"
                      max={entry.frame_count - 1}
                      value={releaseFrames[entry.entry_id] ?? entry.release_frame ?? ''}
                      onChange={(event) => {
                        setReleaseFrames((current) => ({
                          ...current,
                          [entry.entry_id]: event.target.value,
                        }))
                      }}
                      required
                    />
                  </label>
                  <div className="review-actions">
                    <button
                      className="primary"
                      type="submit"
                      disabled={busyEntry === entry.entry_id || entry.status === 'processing'}
                    >
                      Save coach review
                    </button>
                    {entry.status === 'ready_for_analysis' && (
                      <button
                        className="secondary-action"
                        type="button"
                        disabled={busyEntry === entry.entry_id}
                        onClick={() => void runPipeline(entry)}
                      >
                        {busyEntry === entry.entry_id ? 'Starting…' : 'Run analysis pipeline'}
                      </button>
                    )}
                  </div>
                </form>
              </aside>
            </div>
            )}
          </article>
        ))}
      </section>
    </>
  )
}
