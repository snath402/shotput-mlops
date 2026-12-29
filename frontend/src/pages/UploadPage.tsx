import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useApi } from '../api'

type AuthUser = {
  role: 'admin' | 'coach' | 'athlete'
  athlete_id: string | null
}

type UploadResult = {
  entry_id: string
  athlete_id: string
  entry_date: string
  throw_style: string
  technique_protocol_id: string
  attempt_context: string | null
  status: string
  frame_count: number
}

type TechniqueProtocol = {
  id: string
  family: string
  display_label: string
  supported_contexts: Array<'competition' | 'training'>
  default_context_hint: 'competition' | 'training' | null
}

type AttemptContextChoice = 'competition' | 'training' | 'unknown'

const NEW_ATHLETE_OPTION = '__new_athlete__'

const FAMILY_LABELS: Record<string, string> = {
  stationary: 'Stationary',
  step_shuffle: 'Step / shuffle',
  linear_glide: 'Glide',
  rotational: 'Turn / rotational',
  seated_put: 'Seated',
  unknown: 'Unknown',
}

function localDate() {
  const now = new Date()
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
  return now.toISOString().slice(0, 10)
}

export default function UploadPage() {
  const { data: user } = useApi<AuthUser>('/api/auth/me')
  const { data: athletes, error: athletesError } = useApi<string[]>('/api/athletes')
  const { data: techniques, error: techniquesError } =
    useApi<TechniqueProtocol[]>('/api/techniques')
  const [result, setResult] = useState<UploadResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [selectedAthlete, setSelectedAthlete] = useState('')
  const [newAthleteId, setNewAthleteId] = useState('')
  const [createdAthletes, setCreatedAthletes] = useState<string[]>([])
  const [selectedProtocol, setSelectedProtocol] = useState('standing_power_position')
  const [selectedContext, setSelectedContext] =
    useState<AttemptContextChoice>('unknown')
  const selectedTechnique = techniques?.find(({ id }) => id === selectedProtocol)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      const formData = new FormData(form)
      const creatingAthlete = selectedAthlete === NEW_ATHLETE_OPTION
      if (creatingAthlete) {
        formData.set('athlete_id', String(formData.get('new_athlete_id') ?? '').trim())
        formData.delete('new_athlete_id')
      }
      const response = await fetch('/api/uploads', {
        method: 'POST',
        credentials: 'include',
        body: formData,
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? `Upload failed (${response.status})`)
      }
      const uploaded = await response.json() as UploadResult
      setResult(uploaded)
      if (creatingAthlete) {
        setCreatedAthletes((current) =>
          current.includes(uploaded.athlete_id) ? current : [...current, uploaded.athlete_id],
        )
      }
      form.reset()
      setSelectedAthlete('')
      setNewAthleteId('')
      setSelectedProtocol('standing_power_position')
      setSelectedContext('unknown')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Upload failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h1>Upload a throw</h1>
      <p className="muted">
        The video is validated and added to the review queue. Analysis starts only after a coach
        confirms the camera view and release frame.
      </p>
      {athletesError && <p className="error">Could not load athlete list: {athletesError}</p>}
      {techniquesError && <p className="error">Could not load technique list: {techniquesError}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {result && (
        <p className="success" role="status">
          Upload saved for review ({result.frame_count} frames).{' '}
          <Link to="/review">Open the review queue</Link>
        </p>
      )}
      <form className="panel workflow-form" onSubmit={submit}>
        {user?.role !== 'athlete' && (
          <>
            <label>
              Athlete
              <select
                name="athlete_id"
                required
                value={selectedAthlete}
                onChange={(event) => setSelectedAthlete(event.target.value)}
              >
                <option value="" disabled>Select athlete</option>
                {[...new Set([...(athletes ?? []), ...createdAthletes])].map((athlete) => (
                  <option key={athlete}>{athlete}</option>
                ))}
                <option value={NEW_ATHLETE_OPTION}>Add new athlete…</option>
              </select>
            </label>
            {selectedAthlete === NEW_ATHLETE_OPTION && (
              <label>
                New athlete ID
                <input
                  name="new_athlete_id"
                  type="text"
                  value={newAthleteId}
                  onChange={(event) => setNewAthleteId(event.target.value)}
                  pattern="[A-Za-z0-9_-]{1,64}"
                  maxLength={64}
                  placeholder="e.g. athlete_007"
                  required
                />
                <span className="field-help">
                  Use a pseudonymous ID with letters, numbers, underscores, or hyphens.
                </span>
              </label>
            )}
          </>
        )}
        {user?.role === 'athlete' && (
          <p className="notice">Uploading to your linked athlete account: {user.athlete_id}</p>
        )}
        <label>
          Throw date
          <input name="entry_date" type="date" defaultValue={localDate()} required />
        </label>
        <label>
          Technique / approach
          <select
            name="throw_style"
            value={selectedProtocol}
            onChange={(event) => {
              const nextProtocol = techniques?.find(({ id }) => id === event.target.value)
              setSelectedProtocol(event.target.value)
              if (
                selectedContext !== 'unknown' &&
                nextProtocol &&
                !nextProtocol.supported_contexts.includes(selectedContext)
              ) {
                setSelectedContext('unknown')
              }
            }}
            required
          >
            {(techniques ?? []).map((protocol) => (
              <option key={protocol.id} value={protocol.id}>
                {FAMILY_LABELS[protocol.family] ?? protocol.family} — {protocol.display_label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Attempt context
          <select
            name="attempt_context"
            value={selectedContext}
            onChange={(event) =>
              setSelectedContext(event.target.value as AttemptContextChoice)
            }
            required
          >
            <option value="unknown">Unknown / not recorded</option>
            {selectedTechnique?.supported_contexts.includes('competition') && (
              <option value="competition">Competition</option>
            )}
            {selectedTechnique?.supported_contexts.includes('training') && (
              <option value="training">Training</option>
            )}
          </select>
          <span className="field-help">
            This is recorded as selected, not inferred from the technique or video.
          </span>
        </label>
        <label>
          Throwing hand
          <select name="throwing_hand" defaultValue="right" required>
            <option value="right">Right</option>
            <option value="left">Left</option>
          </select>
        </label>
        <label>
          Camera view estimate
          <select name="camera_view" defaultValue="unknown" required>
            <option value="unknown">Unknown / unsure</option>
            <option value="side">Side</option>
            <option value="front">Front</option>
            <option value="rear">Rear</option>
            <option value="oblique">Oblique</option>
          </select>
          <span className="field-help">Your selection is an estimate; a coach confirms it before analysis.</span>
        </label>
        <label>
          Notes
          <textarea name="notes" rows={3} maxLength={2000} placeholder="Optional context for your coach" />
        </label>
        <label>
          Video file
          <input
            name="file"
            type="file"
            accept=".mp4,.mov,.m4v,.avi,.mkv,.webm,video/*"
            required
          />
          <span className="field-help">MP4, MOV, M4V, AVI, MKV or WebM. Maximum size is set by the server.</span>
        </label>
        <button
          className="primary"
          type="submit"
          disabled={
            busy || !user || !techniques || Boolean(athletesError) || Boolean(techniquesError)
          }
        >
          {busy ? 'Validating and uploading…' : 'Upload for coach review'}
        </button>
      </form>
    </>
  )
}
