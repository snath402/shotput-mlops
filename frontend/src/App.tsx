import { useEffect, useState } from 'react'
import './App.css'

// The shape of /api/overview. TypeScript checks we only use fields that exist.
type Overview = {
  project: string
  backlog_total: number
  backlog_statuses: Record<string, number>
  progress_entries: number
  attempts_total: number
  attempts_complete: number
}

function StatTile({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className={`tile tile-${tone}`}>
      <span className="tile-value">{value}</span>
      <span className="tile-label">{label}</span>
    </div>
  )
}

export default function App() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Runs once after the first render: fetch the data, then store it in state.
  useEffect(() => {
    fetch('/api/overview')
      .then((response) => {
        if (!response.ok) throw new Error(`API returned ${response.status}`)
        return response.json()
      })
      .then(setOverview)
      .catch((err: Error) => setError(err.message))
  }, [])

  if (error) return <main className="page"><p className="error">Could not load overview: {error}</p></main>
  if (!overview) return <main className="page"><p>Loading…</p></main>

  const done = overview.backlog_statuses['Done'] ?? 0
  const todo = overview.backlog_statuses['To Do'] ?? 0

  return (
    <main className="page">
      <header className="hero">
        <h1>{overview.project}</h1>
        <p>Evidence-linked shot-put video review</p>
      </header>

      <section className="tiles">
        <StatTile label="Backlog tasks" value={overview.backlog_total} tone="blue" />
        <StatTile label="Done" value={done} tone="green" />
        <StatTile label="To do" value={todo} tone="amber" />
        <StatTile label="Attempts" value={overview.attempts_total} tone="purple" />
        <StatTile label="Attempts complete" value={overview.attempts_complete} tone="teal" />
        <StatTile label="Progress log entries" value={overview.progress_entries} tone="pink" />
      </section>
    </main>
  )
}