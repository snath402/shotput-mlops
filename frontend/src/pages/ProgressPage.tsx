import { useState } from 'react'
import { useApi } from '../api'

type ProgressEntry = {
  entry_id: string
  date_or_period: string
  phase: string
  task: string
  what_was_done: string
  status: string
  next_action: string
}

export default function ProgressPage() {
  const { data, error } = useApi<ProgressEntry[]>('/api/progress')
  const [filter, setFilter] = useState('All')

  if (error) return <p className="error">Could not load progress: {error}</p>
  if (!data) return <p>Loading…</p>

  const statuses = ['All', ...Array.from(new Set(data.map((entry) => entry.status))).sort()]
  const shown = filter === 'All'
    ? data
    : data.filter((entry) => entry.status === filter)

  return (
    <>
      <h1>Progress log</h1>
      <div className="filters" aria-label="Filter progress by status">
        {statuses.map((status) => (
          <button
            key={status}
            className={status === filter ? 'chip chip-active' : 'chip'}
            type="button"
            onClick={() => setFilter(status)}
          >
            {status}
          </button>
        ))}
      </div>
      <div className="progress-list">
        {shown.map((entry) => (
          <article className="progress-entry" key={entry.entry_id}>
            <div className="progress-entry-head">
              <div>
                <span className="progress-id">{entry.entry_id}</span>
                <h2>{entry.task}</h2>
              </div>
              <span className={`status status-${entry.status === 'Done' ? 'done' : 'todo'}`}>
                {entry.status}
              </span>
            </div>
            <dl className="progress-facts">
              <dt>Phase</dt>
              <dd>{entry.phase || 'Unspecified'}</dd>
              <dt>Date</dt>
              <dd>{entry.date_or_period || 'Unspecified'}</dd>
            </dl>
            <p>{entry.what_was_done}</p>
            {entry.next_action && (
              <p className="progress-next"><strong>Next:</strong> {entry.next_action}</p>
            )}
          </article>
        ))}
      </div>
    </>
  )
}
