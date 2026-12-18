import { useState } from 'react'
import { Link } from 'react-router'
import { useApi } from '../api'

type AuthUser = { role: 'admin' | 'coach' | 'athlete'; athlete_id: string | null }

export type LogEntry = {
  entry_id: string
  athlete_id: string
  session_id: string
  technique: string
  attempt_id: string
  entry_date: string
  date_source: string
  throw_style: string | null
  throwing_hand: string | null
  camera_view: string | null
  notes: string
  status: string
  error: string | null
  video_available: boolean
  analysis_available: boolean
  uploaded: boolean
}

export default function VideoLogPage() {
  const { data: user } = useApi<AuthUser>('/api/auth/me')
  const { data: athletes, error: athletesError } = useApi<string[]>('/api/athletes')
  const [selectedAthlete, setSelectedAthlete] = useState('')
  const logPath = selectedAthlete
    ? `/api/log?athlete_id=${encodeURIComponent(selectedAthlete)}`
    : '/api/log'
  const { data: entries, error } = useApi<LogEntry[]>(logPath)
  if (error) return <p className="error">Could not load video log: {error}</p>
  if (!entries) return <p>Loading video log…</p>

  const canFilter = user?.role !== 'athlete'

  return (
    <>
      <h1>Video log</h1>
      <p className="muted">Dated throw entries, newest first. Historical dates may use artifact timestamps.</p>
      {athletesError && <p className="error">Could not load athlete list: {athletesError}</p>}
      {canFilter && (
        <div className="filters">
          <label>
            Athlete
            <select
              aria-label="Filter by athlete"
              value={selectedAthlete}
              onChange={(event) => setSelectedAthlete(event.target.value)}
            >
              <option value="">All athletes</option>
              {(athletes ?? []).map((athlete) => <option key={athlete}>{athlete}</option>)}
            </select>
          </label>
        </div>
      )}
      {entries.length === 0 ? (
        <p className="muted">No video entries yet. Upload a throw to start the log.</p>
      ) : (
        <ol className="timeline">
          {entries.map((entry) => (
            <li className="timeline-entry" key={entry.entry_id}>
              <div className="timeline-date">
                <strong>{entry.entry_date === 'unknown' ? 'Date unavailable' : entry.entry_date}</strong>
                {entry.date_source !== 'upload' && entry.date_source !== 'annotation' && (
                  <span className="muted">Date from {entry.date_source}</span>
                )}
              </div>
              <article className="panel timeline-card">
                <header className="card-head">
                  <span className="athlete">{entry.athlete_id.replaceAll('_', ' ')}</span>
                  <span className={`pill pill-${entry.status}`}>{entry.status.replaceAll('_', ' ')}</span>
                </header>
                <h2>{entry.throw_style?.replaceAll('_', ' ') ?? entry.technique.replaceAll('_', ' ')}</h2>
                <p className="muted">
                  {entry.session_id} · {entry.throwing_hand ? `${entry.throwing_hand} hand` : 'hand not recorded'}
                  {entry.camera_view ? ` · ${entry.camera_view} view` : ''}
                </p>
                {entry.notes && <p>{entry.notes}</p>}
                {entry.error && <p className="error">{entry.error}</p>}
                {entry.video_available && (
                  <video
                    className="log-video"
                    controls
                    preload="metadata"
                    src={`/api/log/${entry.entry_id}/video`}
                  />
                )}
                {entry.analysis_available && (
                  <Link
                    to={`/attempts/${entry.athlete_id}/${entry.session_id}/${entry.technique}/${entry.attempt_id}`}
                    className="back"
                  >
                    Open attempt analysis
                  </Link>
                )}
              </article>
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
