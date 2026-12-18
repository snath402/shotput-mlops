import { useState } from 'react'
import PlotlyBasic from 'plotly.js-basic-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'
import type { Data, Layout } from 'plotly.js'
import { Link, useParams } from 'react-router'
import { useApi } from '../api'
import StatusBadge from '../components/StatusBadge'

const Plot = createPlotlyComponent(PlotlyBasic)

type Metric = {
  field: string
  label: string
  unit: string
  release_value: number | null
  prior_median: number | null
  range_min?: number | null
  range_max?: number | null
  samples: number
  not_assessed_reason: string | null
  quality_status: string
  quality_reason: string
}

type SeriesPoint = {
  frame_index: number
  seconds_from_release: number
  [field: string]: number | null
}

type Review = {
  release_frame: number | null
  release_frame_source?: string | null
  throwing_hand?: string
  camera_view: string | null
  camera_view_source: string | null
  camera_view_category: string
  measurement_quality_notice: string
  observed_range_scope?: string
  excluded_signals?: Record<string, string>
  unavailable_reason?: string
  knee_angles: Metric[]
  kinetic_chain: Metric[]
  hip_shoulder_separation: Metric | null
  series: SeriesPoint[]
}

type PhaseEvent = {
  event_name: string
  outcome: string
  candidate_start_frame: number | null
  candidate_end_frame: number | null
  confidence: number | null
  source: string
  review_status: string
  visibility: string
  note: string
}

type Reliability = {
  signal: string
  camera_view: string
  camera_view_status: string
  analysis_window: string
  visibility_evidence: string
  availability: string
  usability: string
  reason_or_note: string
}

type Insights = {
  available: boolean
  frame_count: number | null
  events: PhaseEvent[]
  reliability: Reliability[]
}

type Attempt = {
  athlete_id: string
  session_id: string
  technique: string
  attempt_id: string
  release_frame: number | null
  release_frame_source: string | null
  release_frame_quality: { status: string; reason: string }
  assets: Record<string, boolean>
}

const ASSET_LABELS: Record<string, string> = {
  knee_angles: 'Knee angles',
  kinetic_chain_signals: 'Movement signals',
  landmark_frames: 'Landmark frames',
}

const CHART_COLORS = ['#176B87', '#D65A45', '#2E8B72', '#8B6FA8', '#D49A29']

function format(value: number | null | undefined, digits = 1) {
  return value == null ? '—' : value.toFixed(digits)
}

function formatRange(metric: Metric) {
  if (metric.range_min == null || metric.range_max == null) return '—'
  const digits = metric.unit === 'degrees' ? 1 : 2
  return `${metric.range_min.toFixed(digits)}–${metric.range_max.toFixed(digits)}`
}

function MetricTable({ title, metrics }: { title: string; metrics: Metric[] }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {metrics.length === 0 ? (
        <p className="muted">No measurements are available.</p>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Signal</th>
                <th>At release</th>
                <th>Pre-release median</th>
                <th>Observed range</th>
                <th>Samples</th>
                <th>Quality</th>
                <th>Qualification</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map((metric) => (
                <tr key={metric.field}>
                  <td>{metric.label} <span className="muted">({metric.unit})</span></td>
                  <td>
                    {metric.not_assessed_reason
                      ? 'Not assessed'
                      : format(metric.release_value, metric.unit === 'degrees' ? 1 : 2)}
                  </td>
                  <td>{format(metric.prior_median, metric.unit === 'degrees' ? 1 : 2)}</td>
                  <td>{formatRange(metric)}</td>
                  <td>{metric.samples}</td>
                  <td>
                    <StatusBadge status={metric.quality_status} reason={metric.quality_reason} />
                  </td>
                  <td>{metric.not_assessed_reason ?? metric.quality_reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function toggleField(current: string[], field: string) {
  return current.includes(field)
    ? current.filter((value) => value !== field)
    : [...current, field]
}

function SignalChart({
  title,
  axisTitle,
  metrics,
  selectedFields,
  series,
  releaseFrame,
  onToggle,
}: {
  title: string
  axisTitle: string
  metrics: Metric[]
  selectedFields: string[]
  series: SeriesPoint[]
  releaseFrame: number | null
  onToggle: (field: string) => void
}) {
  const traces: Data[] = []
  for (const [index, metric] of metrics.entries()) {
    if (!selectedFields.includes(metric.field)) continue
    const color = CHART_COLORS[index % CHART_COLORS.length]
    const points = series.filter((point) => point[metric.field] != null)
    if (points.length === 0) continue
    traces.push({
      type: 'scatter',
      mode: 'lines+markers',
      name: metric.label,
      x: points.map((point) => point.seconds_from_release),
      y: points.map((point) => point[metric.field]),
      customdata: points.map((point) => point.frame_index),
      line: { color, width: 2 },
      marker: { size: 5, color },
      connectgaps: false,
      hovertemplate:
        '%{fullData.name}<br>Frame %{customdata}<br>%{x:+.3f} s from release'
        + `<br>%{y:.${metric.unit === 'degrees' ? 1 : 2}f} ${metric.unit}<extra></extra>`,
    })
    if (metric.release_value != null) {
      traces.push({
        type: 'scatter',
        mode: 'markers+text',
        name: `${metric.label} at release`,
        x: [0],
        y: [metric.release_value],
        text: [metric.release_value.toFixed(metric.unit === 'degrees' ? 1 : 2)],
        textposition: index % 2 === 0 ? 'top center' : 'bottom center',
        textfont: { color, size: 11 },
        showlegend: false,
        marker: {
          size: 10,
          symbol: 'diamond',
          color,
          line: { width: 1, color: 'white' },
        },
        hovertemplate:
          `${metric.label} at release<br>Frame ${releaseFrame ?? 'unavailable'}`
          + `<br>%{y:.${metric.unit === 'degrees' ? 1 : 2}f} ${metric.unit}<extra></extra>`,
      })
    }
  }

  const layout: Partial<Layout> = {
    autosize: true,
    height: 420,
    hovermode: 'x unified',
    margin: { l: 70, r: 20, t: 24, b: 55 },
    legend: { orientation: 'h', y: 1.12, x: 0 },
    xaxis: {
      title: { text: 'Seconds from annotated release' },
      rangeslider: { visible: true, thickness: 0.08 },
    },
    yaxis: { title: { text: axisTitle }, automargin: true },
    shapes: [{
      type: 'line',
      xref: 'x',
      yref: 'paper',
      x0: 0,
      x1: 0,
      y0: 0,
      y1: 1,
      line: { color: '#d94841', dash: 'dash', width: 1.5 },
    }],
    annotations: [{
      x: 0,
      y: 1,
      xref: 'x',
      yref: 'paper',
      text: 'Release',
      showarrow: false,
      xanchor: 'left',
      yanchor: 'bottom',
      font: { color: '#b42318' },
    }],
  }

  return (
    <section className="panel">
      <h2>{title}</h2>
      <div className="signal-options" role="group" aria-label={`${title} series`}>
        {metrics.map((metric) => (
          <label key={metric.field} className="signal-option">
            <input
              type="checkbox"
              checked={selectedFields.includes(metric.field)}
              onChange={() => onToggle(metric.field)}
            />
            {metric.label}
          </label>
        ))}
      </div>
      {traces.length > 0 ? (
        <Plot
          data={traces}
          layout={layout}
          config={{ displaylogo: false, responsive: true }}
          useResizeHandler
          style={{ width: '100%', height: '420px' }}
        />
      ) : (
        <p className="muted">Select a signal with quality-qualified samples to plot.</p>
      )}
    </section>
  )
}

function eventColor(event: PhaseEvent) {
  if (event.source === 'existing_human') return '#2878bd'
  if (event.outcome === 'visible') return '#2e8b72'
  if (event.outcome === 'ambiguous') return '#d97706'
  if (event.outcome === 'occluded') return '#64748b'
  return '#9299a3'
}

function PhaseTimeline({ insights }: { insights: Insights }) {
  const frameCount = insights.frame_count
  if (frameCount == null || frameCount <= 0 || insights.events.length === 0) return null

  const left = 230
  const right = 980
  const top = 32
  const rowHeight = 32
  const height = top + rowHeight * insights.events.length + 16
  const xFor = (frame: number) =>
    left + ((right - left) * frame) / Math.max(frameCount - 1, 1)
  const release = insights.events.find(
    (event) => event.event_name === 'release' && event.candidate_start_frame != null,
  )
  const releaseFrame = release?.candidate_start_frame
  const releaseX = releaseFrame == null ? null : xFor(releaseFrame)

  return (
    <svg
      className="phase-timeline"
      viewBox={`0 0 1000 ${height}`}
      role="img"
      aria-label="Candidate phase events by source video frame"
    >
      <line x1={left} y1="18" x2={left} y2={height - 8} stroke="#cbd5e1" />
      {releaseX != null && (
        <>
          <line
            x1={releaseX}
            y1="18"
            x2={releaseX}
            y2={height - 8}
            stroke="#b42318"
            strokeDasharray="5 4"
          />
          <text x={releaseX + 5} y="14" fill="#b42318">
            release
          </text>
        </>
      )}
      {insights.events.map((event, index) => {
        const y = top + index * rowHeight
        const start = event.candidate_start_frame
        const end = event.candidate_end_frame ?? start ?? 0
        return (
          <g key={`${event.event_name}-${index}`}>
            <text x={left - 10} y={y + 5} textAnchor="end" className="timeline-label">
              {event.event_name.replaceAll('_', ' ')}
            </text>
            {start == null ? (
              <text x={left + 8} y={y + 5} fill={eventColor(event)} className="timeline-label">
                {event.outcome.replaceAll('_', ' ')}
              </text>
            ) : end === start ? (
              <circle cx={xFor(start)} cy={y} r="6" fill={eventColor(event)}>
                <title>{`${event.event_name}: frame ${start} (${event.outcome})`}</title>
              </circle>
            ) : (
              <rect
                x={xFor(start)}
                y={y - 7}
                width={Math.max(3, xFor(end) - xFor(start))}
                height="14"
                rx="6"
                fill={eventColor(event)}
              >
                <title>{`${event.event_name}: frames ${start}–${end} (${event.outcome})`}</title>
              </rect>
            )}
          </g>
        )
      })}
    </svg>
  )
}

function PhaseAndReliability({ insights }: { insights: Insights }) {
  const confirmed = insights.events.filter((event) => event.source === 'existing_human').length
  const pending = insights.events.filter(
    (event) => event.review_status === 'needs_human_confirmation',
  ).length

  return (
    <section className="panel">
      <h2>Phase and reliability review</h2>
      {!insights.available ? (
        <p className="muted">No phase-event or reliability audit rows are available for this attempt.</p>
      ) : (
        <>
          <div className="insight-stats">
            <div><strong>{insights.events.length}</strong><span>Events in review</span></div>
            <div><strong>{confirmed}</strong><span>Existing human-confirmed</span></div>
            <div><strong>{pending}</strong><span>Candidates to confirm</span></div>
          </div>
          <PhaseTimeline insights={insights} />
          {insights.events.length > 0 && (
            <details className="review-details">
              <summary>Phase event details and review notes</summary>
              <div className="table-scroll">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Event</th><th>Outcome</th><th>Candidate frames</th>
                      <th>Visibility</th><th>Confidence</th><th>Source / status</th><th>Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {insights.events.map((event, index) => (
                      <tr key={`${event.event_name}-${index}`}>
                        <td>{event.event_name.replaceAll('_', ' ')}</td>
                        <td>{event.outcome.replaceAll('_', ' ')}</td>
                        <td>
                          {event.candidate_start_frame == null
                            ? '—'
                            : `${event.candidate_start_frame}–${event.candidate_end_frame ?? event.candidate_start_frame}`}
                        </td>
                        <td>{event.visibility || '—'}</td>
                        <td>{event.confidence == null ? '—' : `${(event.confidence * 100).toFixed(0)}%`}</td>
                        <td>
                          {event.source.replaceAll('_', ' ')}
                          {event.review_status && ` · ${event.review_status.replaceAll('_', ' ')}`}
                        </td>
                        <td>{event.note || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
          {insights.reliability.length > 0 && (
            <>
              <h3 className="subheading">Pose-signal reliability audit</h3>
              <div className="table-scroll">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Signal</th><th>View / status</th><th>Analysis window</th>
                      <th>Visibility evidence</th><th>Availability / usability</th><th>Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {insights.reliability.map((item, index) => (
                      <tr key={`${item.signal}-${index}`}>
                        <td>{item.signal.replaceAll('_', ' ')}</td>
                        <td>{item.camera_view || 'unknown'} · {item.camera_view_status || 'not recorded'}</td>
                        <td>{item.analysis_window || '—'}</td>
                        <td>{item.visibility_evidence || '—'}</td>
                        <td>{item.availability || '—'} · {item.usability || '—'}</td>
                        <td>{item.reason_or_note || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </section>
  )
}

function AttemptDetailContent({
  base,
  athleteId,
  sessionId,
  technique,
  attemptId,
}: {
  base: string
  athleteId: string | undefined
  sessionId: string | undefined
  technique: string | undefined
  attemptId: string | undefined
}) {
  const review = useApi<Review>(`${base}/review`)
  const insights = useApi<Insights>(`${base}/insights`)
  const attempts = useApi<Attempt[]>('/api/attempts')
  const [selectedKnees, setSelectedKnees] = useState<string[] | null>(null)
  const [selectedUnit, setSelectedUnit] = useState<string | null>(null)
  const [selectedKinetic, setSelectedKinetic] = useState<Record<string, string[]>>({})

  if (review.error) return <p className="error">Could not load review: {review.error}</p>
  if (!review.data) return <p>Loading attempt review…</p>
  const data = review.data

  const attempt = attempts.data?.find(
    (item) => item.athlete_id === athleteId && item.session_id === sessionId
      && item.technique === technique && item.attempt_id === attemptId,
  )
  const excluded = data.excluded_signals ?? {}
  const kneeMetrics = data.knee_angles.filter(
    (metric) => metric.samples > 0 && !excluded[metric.field]
      && data.series.some((point) => point[metric.field] != null),
  )
  const shownKnees = selectedKnees === null
    ? kneeMetrics.map((metric) => metric.field)
    : selectedKnees.filter((field) => kneeMetrics.some((metric) => metric.field === field))

  const kineticMetrics = [
    ...data.kinetic_chain,
    ...(data.hip_shoulder_separation ? [data.hip_shoulder_separation] : []),
  ].filter(
    (metric) => metric.samples > 0 && !excluded[metric.field]
      && data.series.some((point) => point[metric.field] != null),
  )
  const metricsByUnit = new Map<string, Metric[]>()
  for (const metric of kineticMetrics) {
    metricsByUnit.set(metric.unit, [...(metricsByUnit.get(metric.unit) ?? []), metric])
  }
  const units = [...metricsByUnit.keys()]
  const activeUnit = selectedUnit && metricsByUnit.has(selectedUnit)
    ? selectedUnit
    : units[0]
  const activeKineticMetrics = activeUnit ? metricsByUnit.get(activeUnit) ?? [] : []
  const shownKinetic = activeUnit
    ? selectedKinetic[activeUnit] ?? activeKineticMetrics.map((metric) => metric.field)
    : []
  const plots = Object.entries(attempt?.assets ?? {})
  const insightsData = insights.data

  return (
    <>
      <Link to="/attempts" className="back">← All attempts</Link>
      <h1>{athleteId?.replace('_', ' ')} · {attemptId}</h1>

      <section className="panel view-panel">
        <h2>Camera view and release annotation</h2>
        <dl className="facts">
          <dt>Camera view</dt>
          <dd>{data.camera_view ?? 'not recorded'} <span className="muted">({data.camera_view_category})</span></dd>
          <dt>View source</dt>
          <dd>{data.camera_view_source?.replaceAll('_', ' ') ?? 'not recorded'}</dd>
          <dt>Release frame</dt>
          <dd>
            {data.release_frame ?? '—'}{' '}
            {attempt
              ? <StatusBadge {...attempt.release_frame_quality} />
              : attempts.error
                ? <span className="error">Quality status unavailable: {attempts.error}</span>
              : <span className="muted">Loading quality status…</span>}
            {data.release_frame_source && (
              <span className="muted"> · {data.release_frame_source}</span>
            )}
          </dd>
          <dt>Throwing hand</dt><dd>{data.throwing_hand || '—'}</dd>
        </dl>
        <p className="notice">{data.measurement_quality_notice}</p>
      </section>

      {data.unavailable_reason && <p className="warning">{data.unavailable_reason}</p>}

      {data.observed_range_scope && (
        <p className="muted scope-note">{data.observed_range_scope}</p>
      )}
      <MetricTable title="Knee angles" metrics={data.knee_angles} />
      <p className="muted measurement-note">
        Knee values are 2D projected landmark angles. Visibility gaps and camera perspective affect them;
        they are not anatomical 3D angles, a score, or a clinical measurement.
      </p>
      <MetricTable title="Kinetic-chain signals" metrics={data.kinetic_chain} />
      {data.hip_shoulder_separation && (
        <MetricTable title="Hip–shoulder separation proxy" metrics={[data.hip_shoulder_separation]} />
      )}
      <p className="muted measurement-note">
        Speeds are normalized image motion in torso lengths/s (s⁻¹), not m/s. These signals do not
        measure force or prove a kinetic sequence.
      </p>

      {!data.unavailable_reason && kneeMetrics.length > 0 && (
        <SignalChart
          title="Interactive release-aligned knee angles"
          axisTitle="2D projected angle (degrees)"
          metrics={kneeMetrics}
          selectedFields={shownKnees}
          series={data.series}
          releaseFrame={data.release_frame}
          onToggle={(field) => setSelectedKnees((current) =>
            toggleField(current ?? kneeMetrics.map((metric) => metric.field), field))}
        />
      )}
      {!data.unavailable_reason && activeUnit && activeKineticMetrics.length > 0 && (
        <section className="panel">
          <h2>Interactive release-aligned movement signals</h2>
          <div className="filters" role="group" aria-label="Signal units">
            {units.map((unit) => (
              <button
                key={unit}
                type="button"
                className={`chip ${(activeUnit === unit) ? 'chip-active' : ''}`}
                onClick={() => setSelectedUnit(unit)}
              >
                {unit === 'degrees' ? 'Angle signals' : unit}
              </button>
            ))}
          </div>
          <SignalChart
            title={activeUnit === 'degrees' ? '2D projected angles' : 'Normalized image motion'}
            axisTitle={activeUnit === 'degrees' ? '2D projected angle (degrees)' : activeUnit}
            metrics={activeKineticMetrics}
            selectedFields={shownKinetic}
            series={data.series}
            releaseFrame={data.release_frame}
            onToggle={(field) => setSelectedKinetic((current) => ({
              ...current,
              [activeUnit]: toggleField(current[activeUnit] ?? activeKineticMetrics.map(
                (metric) => metric.field,
              ), field),
            }))}
          />
        </section>
      )}

      {insights.error && <p className="error">Could not load phase/reliability insights: {insights.error}</p>}
      {insightsData && <PhaseAndReliability insights={insightsData} />}

      <section className="panel">
        <h2>Review artifacts</h2>
        <div className="plots">
          {plots.map(([name, available]) => (
            <figure key={name}>
              <figcaption>{ASSET_LABELS[name] ?? name.replaceAll('_', ' ')}</figcaption>
              {available && !(name === 'knee_angles' && (
                data.unavailable_reason
                || excluded.throw_knee_angle_deg
                || excluded.support_knee_angle_deg
              )) ? (
                <img
                  src={`${base}/assets/${name}`}
                  alt={ASSET_LABELS[name] ?? name.replaceAll('_', ' ')}
                  loading="lazy"
                />
              ) : (
                <p className="muted">Artifact not available or suppressed by measurement quality.</p>
              )}
            </figure>
          ))}
        </div>
      </section>
    </>
  )
}

export default function AttemptDetailPage() {
  const { athleteId, sessionId, technique, attemptId } = useParams()
  const base = `/api/attempts/${athleteId}/${sessionId}/${technique}/${attemptId}`
  return (
    <AttemptDetailContent
      key={base}
      base={base}
      athleteId={athleteId}
      sessionId={sessionId}
      technique={technique}
      attemptId={attemptId}
    />
  )
}
