import { Link, useParams } from 'react-router'
import { useApi } from '../api'
import StatusBadge from '../components/StatusBadge'

type Metric = {
  field: string
  label: string
  unit: string
  release_value: number | null
  prior_median: number | null
  samples: number
  not_assessed_reason: string | null
  quality_status: string
  quality_reason: string
}

type Review = {
  release_frame: number | null
  throwing_hand?: string
  camera_view: string | null
  camera_view_source: string | null
  camera_view_category: string
  measurement_quality_notice: string
  unavailable_reason?: string
  knee_angles: Metric[]
  kinetic_chain: Metric[]
}

type Attempt = {
  athlete_id: string
  session_id: string
  technique: string
  attempt_id: string
  assets: Record<string, boolean>
}

function format(value: number | null) {
  return value === null ? '—' : value.toFixed(1)
}

function MetricTable({ title, metrics }: { title: string; metrics: Metric[] }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      <table className="table">
        <thead>
          <tr><th>Signal</th><th>At release</th><th>Prior median</th><th>Samples</th><th>Quality</th></tr>
        </thead>
        <tbody>
          {metrics.map((metric) => (
            <tr key={metric.field}>
              <td>{metric.label} <span className="muted">({metric.unit})</span></td>
              <td>{metric.not_assessed_reason ? 'Not assessed' : format(metric.release_value)}</td>
              <td>{format(metric.prior_median)}</td>
              <td>{metric.samples}</td>
              <td><StatusBadge status={metric.quality_status} reason={metric.quality_reason} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

export default function AttemptDetailPage() {
  // Read the four path segments from the URL, e.g. /attempts/athlete_001/session_001/...
  const { athleteId, sessionId, technique, attemptId } = useParams()
  const base = `/api/attempts/${athleteId}/${sessionId}/${technique}/${attemptId}`
  const review = useApi<Review>(`${base}/review`)
  const attempts = useApi<Attempt[]>('/api/attempts')

  if (review.error) return <p className="error">Could not load review: {review.error}</p>
  if (!review.data) return <p>Loading…</p>
  const data = review.data

  const attempt = attempts.data?.find(
    (item) => item.athlete_id === athleteId && item.session_id === sessionId
      && item.technique === technique && item.attempt_id === attemptId,
  )
  const plots = Object.entries(attempt?.assets ?? {}).filter(([, available]) => available)

  return (
    <>
      <Link to="/attempts" className="back">← All attempts</Link>
      <h1>{athleteId?.replace('_', ' ')} · {attemptId}</h1>

      <section className="panel view-panel">
        <h2>Camera view</h2>
        <dl className="facts">
          <dt>View</dt><dd>{data.camera_view ?? 'not recorded'} <span className="muted">({data.camera_view_category})</span></dd>
          <dt>Source</dt><dd>{data.camera_view_source?.replaceAll('_', ' ') ?? 'not recorded'}</dd>
          <dt>Release frame</dt><dd>{data.release_frame ?? '—'}</dd>
          <dt>Throwing hand</dt><dd>{data.throwing_hand || '—'}</dd>
        </dl>
        <p className="notice">{data.measurement_quality_notice}</p>
      </section>

      {data.unavailable_reason && <p className="warning">{data.unavailable_reason}</p>}

      <MetricTable title="Knee angles" metrics={data.knee_angles} />
      <MetricTable title="Movement signals" metrics={data.kinetic_chain} />

      {plots.length > 0 && (
        <section className="panel">
          <h2>Plots</h2>
          <div className="plots">
            {plots.map(([name]) => (
              <figure key={name}>
                <img src={`${base}/assets/${name}`} alt={name.replaceAll('_', ' ')} />
                <figcaption>{name.replaceAll('_', ' ')}</figcaption>
              </figure>
            ))}
          </div>
        </section>
      )}
    </>
  )
}