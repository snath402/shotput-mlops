import { useState, type FormEvent } from 'react'
import { useApi } from '../api'

type QueueEntry = {
  entry_id: string
  athlete_id: string
  entry_date: string
  throw_style: string
  throwing_hand: string
  camera_view: string
  notes: string
  frame_count: number
  release_frame: number | null
  status: string
  error: string | null
}

export default function ReviewQueuePage() {
  const [refreshKey, setRefreshKey] = useState(0)
  const [busyEntry, setBusyEntry] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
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
          <p className="muted">Confirm camera view and release frame before running analysis.</p>
        </div>
        <button className="chip" type="button" onClick={() => void refresh()}>Refresh</button>
      </header>
      {loadError && <p className="error" role="alert">{loadError}</p>}
      {actionError && <p className="error" role="alert">{actionError}</p>}
      {!entries && !loadError && <p className="muted">Loading review queue…</p>}
      {entries?.length === 0 && <p className="muted">No uploads are waiting for review.</p>}
      <section className="cards">
        {(entries ?? []).map((entry) => (
          <article className="card review-card" key={entry.entry_id}>
            <header className="card-head">
              <span className="athlete">{entry.athlete_id}</span>
              <span className={`pill pill-${entry.status}`}>{entry.status.replaceAll('_', ' ')}</span>
            </header>
            <h2 className="card-title">{entry.entry_date} · {entry.throw_style.replaceAll('_', ' ')}</h2>
            <p className="muted">{entry.throwing_hand} hand · {entry.frame_count} frames</p>
            {entry.notes && <p>{entry.notes}</p>}
            {entry.error && <p className="error">Pipeline error: {entry.error}</p>}
            <video
              className="review-video"
              controls
              preload="metadata"
              src={`/api/log/${entry.entry_id}/video`}
            />
            {entry.throw_style !== 'standing' ? (
              <p className="warning">
                This throw style is stored for the log, but the current analysis pipeline supports
                standing throws only.
              </p>
            ) : (
              <form className="review-form" onSubmit={(event) => void submitReview(entry, event)}>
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
                <label>
                  Human-confirmed release frame (0–{entry.frame_count - 1})
                  <input
                    name="release_frame"
                    type="number"
                    min="0"
                    max={entry.frame_count - 1}
                    defaultValue={entry.release_frame ?? ''}
                    required
                  />
                </label>
                <button
                  className="primary"
                  type="submit"
                  disabled={busyEntry === entry.entry_id || entry.status === 'processing'}
                >
                  Save coach review
                </button>
              </form>
            )}
            {entry.status === 'ready_for_analysis' && entry.throw_style === 'standing' && (
              <button
                className="primary"
                type="button"
                disabled={busyEntry === entry.entry_id}
                onClick={() => void runPipeline(entry)}
              >
                {busyEntry === entry.entry_id ? 'Starting…' : 'Run analysis pipeline'}
              </button>
            )}
          </article>
        ))}
      </section>
    </>
  )
}
