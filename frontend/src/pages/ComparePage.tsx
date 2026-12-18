import { useState } from 'react'
import { useApi } from '../api'
import StatusBadge from '../components/StatusBadge'
import type { LogEntry } from './VideoLogPage'

type Metric = {
  field: string
  label: string
  unit: string
  release_value: number | null
  quality_status: string
  quality_reason: string
  not_assessed_reason: string | null
}

type Review = {
  release_frame: number | null
  camera_view: string | null
  camera_view_category: string
  measurement_quality_notice: string
  knee_angles: Metric[]
  kinetic_chain: Metric[]
  hip_shoulder_separation: Metric | null
}

function ComparisonColumn({ entry, review }: { entry: LogEntry; review: Review }) {
  const metrics = [
    ...review.knee_angles,
    ...review.kinetic_chain,
    ...(review.hip_shoulder_separation ? [review.hip_shoulder_separation] : []),
  ]
  return (
    <section className="panel comparison-column">
      <h2>{entry.entry_date} · {entry.attempt_id}</h2>
      <p className="muted">{entry.athlete_id} · {entry.throw_style ?? entry.technique}</p>
      {entry.video_available ? (
        <video
          className="compare-video"
          controls
          preload="metadata"
          src={`/api/log/${entry.entry_id}/video`}
        />
      ) : (
        <p className="muted">Source video is unavailable.</p>
      )}
      <dl className="facts">
        <dt>Camera view</dt><dd>{review.camera_view ?? 'not recorded'} ({review.camera_view_category})</dd>
        <dt>Release frame</dt><dd>{review.release_frame ?? '—'}</dd>
      </dl>
      <p className="notice">{review.measurement_quality_notice}</p>
      <div className="table-scroll">
        <table className="table comparison-table">
          <thead><tr><th>Signal</th><th>At release</th><th>Quality</th></tr></thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric.field}>
                <td>{metric.label} <span className="muted">({metric.unit})</span></td>
                <td>{metric.not_assessed_reason ? 'Not assessed' : metric.release_value ?? '—'}</td>
                <td><StatusBadge status={metric.quality_status} reason={metric.quality_reason} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Comparison({ first, second }: { first: LogEntry; second: LogEntry }) {
  const firstReview = useApi<Review>(`/api/log/${first.entry_id}/analysis`)
  const secondReview = useApi<Review>(`/api/log/${second.entry_id}/analysis`)
  if (firstReview.error) return <p className="error">Could not load first analysis: {firstReview.error}</p>
  if (secondReview.error) return <p className="error">Could not load second analysis: {secondReview.error}</p>
  if (!firstReview.data || !secondReview.data) return <p>Loading comparison…</p>

  return (
    <div className="comparison-grid">
      <ComparisonColumn entry={first} review={firstReview.data} />
      <ComparisonColumn entry={second} review={secondReview.data} />
    </div>
  )
}

export default function ComparePage() {
  const { data: entries, error } = useApi<LogEntry[]>('/api/log')
  const [firstId, setFirstId] = useState('')
  const [secondId, setSecondId] = useState('')
  if (error) return <p className="error">Could not load entries: {error}</p>
  if (!entries) return <p>Loading entries…</p>

  const first = entries.find((entry) => entry.entry_id === firstId)
  const candidates = entries.filter(
    (entry) => first && entry.athlete_id === first.athlete_id
      && entry.entry_id !== first.entry_id,
  )
  const second = candidates.find((entry) => entry.entry_id === secondId)
  const comparable = entries.filter((entry) => entry.analysis_available)

  return (
    <>
      <h1>Compare throws</h1>
      <p className="muted">Choose two analysed entries for the same athlete to compare videos and release metrics.</p>
      <div className="compare-selectors panel">
        <label>
          First entry
          <select value={firstId} onChange={(event) => {
            setFirstId(event.target.value)
            setSecondId('')
          }}>
            <option value="">Select an analysed entry</option>
            {comparable.map((entry) => (
              <option key={entry.entry_id} value={entry.entry_id}>
                {entry.athlete_id} · {entry.entry_date} · {entry.attempt_id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Second entry
          <select
            value={second?.entry_id ?? ''}
            disabled={!first}
            onChange={(event) => setSecondId(event.target.value)}
          >
            <option value="">Select another throw</option>
            {candidates.filter((entry) => entry.analysis_available).map((entry) => (
              <option key={entry.entry_id} value={entry.entry_id}>
                {entry.entry_date} · {entry.attempt_id}
              </option>
            ))}
          </select>
        </label>
      </div>
      {comparable.length === 0 && <p className="muted">No completed analyses are available to compare.</p>}
      {first && second && <Comparison first={first} second={second} />}
    </>
  )
}
