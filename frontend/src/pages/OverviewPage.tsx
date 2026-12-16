import { useApi } from '../api'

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

export default function OverviewPage() {
  const { data, error } = useApi<Overview>('/api/overview')
  if (error) return <p className="error">Could not load overview: {error}</p>
  if (!data) return <p>Loading…</p>

  return (
    <>
      <header className="hero">
        <h1>{data.project}</h1>
        <p>Evidence-linked shot-put video review</p>
      </header>
      <section className="tiles">
        <StatTile label="Backlog tasks" value={data.backlog_total} tone="blue" />
        <StatTile label="Done" value={data.backlog_statuses['Done'] ?? 0} tone="green" />
        <StatTile label="To do" value={data.backlog_statuses['To Do'] ?? 0} tone="amber" />
        <StatTile label="Attempts" value={data.attempts_total} tone="purple" />
        <StatTile label="Attempts complete" value={data.attempts_complete} tone="teal" />
        <StatTile label="Progress log entries" value={data.progress_entries} tone="pink" />
      </section>
    </>
  )
}