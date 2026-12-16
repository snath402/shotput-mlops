import { Link } from 'react-router'
import { useApi } from '../api'
import StatusBadge from '../components/StatusBadge'


type Attempt = {
  athlete_id: string
  session_id: string
  technique: string
  throw_style: string
  technique_supported: boolean
  attempt_id: string
  status: string
  manifest_status: string
  release_frame: number | null
  release_frame_source: string | null
  release_frame_quality: { status: string; reason: string }
}

export default function AttemptsPage() {
  const { data, error } = useApi<Attempt[]>('/api/attempts')
  if (error) return <p className="error">Could not load attempts: {error}</p>
  if (!data) return <p>Loading…</p>

  return (
    <>
      <h1>Attempts</h1>
      <p className="muted">{data.length} attempts · hover a badge to see its reason</p>
      <section className="cards">
        {data.map((attempt) => (
          <article
            className={attempt.technique_supported ? 'card' : 'card card-unsupported'}
            key={`${attempt.athlete_id}/${attempt.session_id}/${attempt.technique}/${attempt.attempt_id}`}
          >
            <header className="card-head">
              <span className="athlete">{attempt.athlete_id.replace('_', ' ')}</span>
              <span className={`pill pill-${attempt.status}`}>{attempt.status}</span>
            </header>
            <h2 className="card-title">
              <Link to={`/attempts/${attempt.athlete_id}/${attempt.session_id}/${attempt.technique}/${attempt.attempt_id}`}>
                {attempt.attempt_id}
              </Link>
            </h2>
            <p className="muted">{attempt.technique.replaceAll('_', ' ')} · {attempt.session_id}</p>
            {!attempt.technique_supported && (
              <p className="warning">
                ⚠ Technique not supported by this pipeline ({attempt.throw_style?.replaceAll('_', ' ')}).
                Measurements use standing-throw logic and are not valid.
              </p>
            )}
            <dl className="facts">
              <dt>Release frame</dt>
              <dd>
                {attempt.release_frame ?? '—'}{' '}
                <StatusBadge {...attempt.release_frame_quality} />
              </dd>
              <dt>Manifest</dt>
              <dd>{attempt.manifest_status}</dd>
            </dl>
          </article>
        ))}
      </section>
    </>
  )
}