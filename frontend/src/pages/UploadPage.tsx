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
  status: string
  frame_count: number
}

function localDate() {
  const now = new Date()
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
  return now.toISOString().slice(0, 10)
}

export default function UploadPage() {
  const { data: user } = useApi<AuthUser>('/api/auth/me')
  const { data: athletes, error: athletesError } = useApi<string[]>('/api/athletes')
  const [result, setResult] = useState<UploadResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      const formData = new FormData(form)
      const response = await fetch('/api/uploads', {
        method: 'POST',
        credentials: 'include',
        body: formData,
      })
      if (!response.ok) {
        const body: { detail?: string } = await response.json()
        throw new Error(body.detail ?? `Upload failed (${response.status})`)
      }
      setResult(await response.json() as UploadResult)
      form.reset()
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
      {error && <p className="error" role="alert">{error}</p>}
      {result && (
        <p className="success" role="status">
          Upload saved for review ({result.frame_count} frames).{' '}
          <Link to="/review">Open the review queue</Link>
        </p>
      )}
      <form className="panel workflow-form" onSubmit={submit}>
        {user?.role !== 'athlete' && (
          <label>
            Athlete
            <select name="athlete_id" required defaultValue="">
              <option value="" disabled>Select athlete</option>
              {(athletes ?? []).map((athlete) => <option key={athlete}>{athlete}</option>)}
            </select>
          </label>
        )}
        {user?.role === 'athlete' && (
          <p className="notice">Uploading to your linked athlete account: {user.athlete_id}</p>
        )}
        <label>
          Throw date
          <input name="entry_date" type="date" defaultValue={localDate()} required />
        </label>
        <label>
          Throw style
          <select name="throw_style" defaultValue="standing" required>
            <option value="standing">Standing throw</option>
            <option value="half_glide">Half glide</option>
            <option value="half_spin">Half spin</option>
            <option value="rotational">Rotational</option>
            <option value="other">Other</option>
          </select>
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
        <button className="primary" type="submit" disabled={busy || !user || Boolean(athletesError)}>
          {busy ? 'Validating and uploading…' : 'Upload for coach review'}
        </button>
      </form>
    </>
  )
}
