import { useApi } from '../api'

type Overview = {
  project: string
  backlog_total: number
  backlog_statuses: Record<string, number>
  progress_entries: number
  attempts_total: number
  attempts_complete: number
}

type BacklogTask = {
  Summary: string
  Status: string
  Labels: string
}

const pipelineDomains = [
  { key: 'phase-0', name: 'Phase 0', description: 'Scope & data audit' },
  { key: 'phase-1', name: 'Phase 1', description: 'Video intake & baseline' },
  { key: 'phase-2', name: 'Phase 2', description: 'Pose & event measurements' },
  { key: 'phase-3', name: 'Phase 3', description: 'Advanced analysis & MLOps' },
]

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
  const { data: tasks, error: backlogError } = useApi<BacklogTask[]>('/api/backlog')

  if (error) return <p className="error">Could not load overview: {error}</p>
  if (!data) return <p>Loading…</p>

  const completed = data.backlog_statuses.Done ?? 0
  const completionPercent = data.backlog_total > 0
    ? Math.round((completed / data.backlog_total) * 100)
    : 0
  const phases = pipelineDomains.map((domain) => {
    const domainTasks = (tasks ?? []).filter((task) =>
      task.Labels.split(',').map((label) => label.trim()).includes(domain.key),
    )
    const domainCompleted = domainTasks.filter((task) => task.Status === 'Done').length
    return {
      ...domain,
      total: domainTasks.length,
      completed: domainCompleted,
      percent: domainTasks.length
        ? Math.round((domainCompleted / domainTasks.length) * 100)
        : 0,
    }
  })
  const phaseKeys = pipelineDomains.map((domain) => domain.key)
  const crossCuttingTasks = (tasks ?? []).filter((task) =>
    !task.Labels.split(',').map((label) => label.trim()).some((label) => phaseKeys.includes(label)),
  )
  const crossCuttingCompleted = crossCuttingTasks.filter((task) => task.Status === 'Done').length

  return (
    <>
      <header className="hero">
        <h1>{data.project}</h1>
        <p>Evidence-linked shot-put video review</p>
      </header>
      <section className="tiles">
        <StatTile label="Attempts" value={data.attempts_total} tone="purple" />
        <StatTile label="Attempts complete" value={data.attempts_complete} tone="teal" />
        <StatTile label="Progress log entries" value={data.progress_entries} tone="pink" />
      </section>
      <section className="panel pipeline-tracker">
        <header className="pipeline-heading">
          <div>
            <h2>Project pipeline</h2>
            <p className="muted">
              Overall progress: {completionPercent}%
            </p>
          </div>
          <progress
            className="pipeline-progress"
            value={completed}
            max={Math.max(data.backlog_total, 1)}
            aria-label={`${completionPercent}% overall project progress`}
          />
        </header>
        {backlogError ? (
          <p className="error">Could not load pipeline progress: {backlogError}</p>
        ) : !tasks ? (
          <p className="muted">Loading pipeline progress…</p>
        ) : (
          <div className="pipeline-stages">
            {phases.map((phase) => (
              <article
                className={`pipeline-stage ${phase.percent === 100 ? 'pipeline-stage-complete' : ''}`}
                key={phase.key}
              >
                <span className="pipeline-stage-name">{phase.name}</span>
                <h3>{phase.description}</h3>
                <strong className="pipeline-percent">{phase.percent}%</strong>
                <progress
                  value={phase.completed}
                  max={Math.max(phase.total, 1)}
                  aria-label={`${phase.name}: ${phase.percent}% complete`}
                />
                <span className="muted">{phase.completed} of {phase.total} tasks</span>
              </article>
            ))}
            <article
              className={`pipeline-stage ${crossCuttingTasks.length > 0 && crossCuttingCompleted === crossCuttingTasks.length ? 'pipeline-stage-complete' : ''}`}
              key="cross-cutting"
            >
              <span className="pipeline-stage-name">Cross-cutting</span>
              <h3>Dashboard & project operations</h3>
              <strong className="pipeline-percent">
                {crossCuttingTasks.length
                  ? Math.round((crossCuttingCompleted / crossCuttingTasks.length) * 100)
                  : 0}%
              </strong>
              <progress
                value={crossCuttingCompleted}
                max={Math.max(crossCuttingTasks.length, 1)}
                aria-label={`Cross-cutting work: ${crossCuttingTasks.length ? Math.round((crossCuttingCompleted / crossCuttingTasks.length) * 100) : 0}% complete`}
              />
              <span className="muted">
                {crossCuttingCompleted} of {crossCuttingTasks.length} tasks
              </span>
            </article>
          </div>
        )}
      </section>
    </>
  )
}