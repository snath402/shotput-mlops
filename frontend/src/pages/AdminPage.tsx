import { useEffect, useState, type FormEvent } from 'react'

type User = {
  id: number
  username: string
  role: 'admin' | 'coach' | 'athlete'
  athlete_id: string | null
  display_name: string
  enabled: boolean
}

type Assignment = {
  coach_user_id: number
  coach_username: string
  athlete_id: string
  assigned_at: string
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, credentials: 'include' })
  if (!response.ok) {
    const body: { detail?: string } = await response.json()
    throw new Error(body.detail ?? `Request failed (${response.status})`)
  }
  return await response.json() as T
}

export default function AdminPage() {
  const [users, setUsers] = useState<User[]>([])
  const [athletes, setAthletes] = useState<string[]>([])
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    Promise.all([
      requestJson<User[]>('/api/admin/users'),
      requestJson<string[]>('/api/athletes'),
      requestJson<Assignment[]>('/api/admin/coach-assignments'),
    ]).then(([userRows, athleteRows, assignmentRows]) => {
      if (!active) return
      setUsers(userRows)
      setAthletes(athleteRows)
      setAssignments(assignmentRows)
      setError(null)
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : 'Could not load admin data')
    })
    return () => { active = false }
  }, [refreshKey])

  async function createUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const role = String(values.get('role'))
    setBusy(true)
    setError(null)
    try {
      await requestJson<User>('/api/admin/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: values.get('username'),
          password: values.get('password'),
          role,
          display_name: values.get('display_name'),
          athlete_id: role === 'athlete' ? values.get('athlete_id') : null,
        }),
      })
      form.reset()
      setRefreshKey((key) => key + 1)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create user')
    } finally {
      setBusy(false)
    }
  }

  async function disableUser(user: User) {
    setBusy(true)
    setError(null)
    try {
      await requestJson(`/api/admin/users/${user.id}/disable`, { method: 'POST' })
      setRefreshKey((key) => key + 1)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not disable user')
    } finally {
      setBusy(false)
    }
  }

  async function assignCoach(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    setBusy(true)
    setError(null)
    try {
      await requestJson('/api/admin/coach-assignments', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          coach_user_id: Number(values.get('coach_user_id')),
          athlete_id: values.get('athlete_id'),
        }),
      })
      form.reset()
      setRefreshKey((key) => key + 1)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not assign coach')
    } finally {
      setBusy(false)
    }
  }

  async function removeAssignment(assignment: Assignment) {
    setBusy(true)
    setError(null)
    const query = new URLSearchParams({
      coach_user_id: String(assignment.coach_user_id),
      athlete_id: assignment.athlete_id,
    })
    try {
      await requestJson(`/api/admin/coach-assignments?${query}`, { method: 'DELETE' })
      setRefreshKey((key) => key + 1)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not remove assignment')
    } finally {
      setBusy(false)
    }
  }

  const coaches = users.filter((user) => user.role === 'coach' && user.enabled)

  return (
    <>
      <h1>Admin · Users and athletes</h1>
      {error && <p className="error" role="alert">{error}</p>}

      <section className="panel">
        <h2>Create a user</h2>
        <form className="workflow-form admin-form" onSubmit={(event) => void createUser(event)}>
          <label>Username<input name="username" minLength={3} maxLength={64} required /></label>
          <label>Display name<input name="display_name" maxLength={100} required /></label>
          <label>
            Role
            <select name="role" defaultValue="coach">
              <option value="coach">Coach</option>
              <option value="athlete">Athlete</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <label>
            Link athlete ID
            <select name="athlete_id" defaultValue="">
              <option value="">Select athlete (required for athlete role)</option>
              {athletes.map((athlete) => <option key={athlete}>{athlete}</option>)}
            </select>
          </label>
          <label>
            Temporary password
            <input name="password" type="password" minLength={12} maxLength={256} required />
            <span className="field-help">At least 12 characters. Share it securely and have the user change it out of band.</span>
          </label>
          <button className="primary" type="submit" disabled={busy}>Create user</button>
        </form>
      </section>

      <section className="panel">
        <h2>Users</h2>
        <div className="table-scroll">
          <table className="table">
            <thead><tr><th>User</th><th>Role</th><th>Athlete link</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.display_name} <span className="muted">({user.username})</span></td>
                  <td>{user.role}</td>
                  <td>{user.athlete_id ?? '—'}</td>
                  <td>{user.enabled ? 'Enabled' : 'Disabled'}</td>
                  <td>
                    {user.enabled && (
                      <button
                        className="danger-button"
                        type="button"
                        disabled={busy}
                        onClick={() => void disableUser(user)}
                      >
                        Disable
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2>Assign coaches</h2>
        <form className="workflow-form admin-form" onSubmit={(event) => void assignCoach(event)}>
          <label>
            Coach
            <select name="coach_user_id" defaultValue="" required>
              <option value="" disabled>Select coach</option>
              {coaches.map((coach) => <option key={coach.id} value={coach.id}>{coach.display_name}</option>)}
            </select>
          </label>
          <label>
            Athlete
            <select name="athlete_id" defaultValue="" required>
              <option value="" disabled>Select athlete</option>
              {athletes.map((athlete) => <option key={athlete}>{athlete}</option>)}
            </select>
          </label>
          <button className="primary" type="submit" disabled={busy || coaches.length === 0}>
            Assign coach
          </button>
        </form>
        {assignments.length === 0 ? (
          <p className="muted">No coach assignments yet.</p>
        ) : (
          <ul className="assignment-list">
            {assignments.map((assignment) => (
              <li key={`${assignment.coach_user_id}/${assignment.athlete_id}`}>
                <span>{assignment.coach_username} → {assignment.athlete_id}</span>
                <button
                  className="danger-button"
                  type="button"
                  disabled={busy}
                  onClick={() => void removeAssignment(assignment)}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
