import { NavLink, Route, Routes } from 'react-router'
import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import './App.css'
import OverviewPage from './pages/OverviewPage'
import BacklogPage from './pages/BacklogPage'
import AttemptsPage from './pages/AttemptsPage'
import UploadPage from './pages/UploadPage'
import ReviewQueuePage from './pages/ReviewQueuePage'
import VideoLogPage from './pages/VideoLogPage'
import ComparePage from './pages/ComparePage'
import AdminPage from './pages/AdminPage'

const AttemptDetailPage = lazy(() => import('./pages/AttemptDetailPage'))

type AuthUser = {
  id: number
  username: string
  role: 'admin' | 'coach' | 'athlete'
  athlete_id: string | null
  display_name: string
}

function ComingSoon({ title }: { title: string }) {
  return <><h1>{title}</h1><p className="muted">Coming next.</p></>
}

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [checking, setChecking] = useState(true)
  const [demoMode, setDemoMode] = useState(false)
  const [darkMode, setDarkMode] = useState(
    localStorage.getItem('theme') === 'dark'
  )

  useEffect(() => {
    let active = true
    fetch('/api/auth/me', { credentials: 'include' })
      .then((response) => response.ok ? response.json() : null)
      .then((json: AuthUser | null) => { if (active) setUser(json) })
      .catch(() => { if (active) setUser(null) })
      .finally(() => { if (active) setChecking(false) })
    fetch('/api/runtime')
      .then((response) => response.ok ? response.json() : null)
      .then((json: { demo_mode: boolean } | null) => {
        if (active && json) setDemoMode(json.demo_mode)
      })
      .catch(() => { if (active) setDemoMode(false) })
    return () => { active = false }
  }, [])

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({
        username: form.get('username'),
        password: form.get('password'),
      }),
    })
    if (!response.ok) {
      alert('Invalid username or password')
      return
    }
    setUser(await response.json())
  }

  async function logout() {
    await fetch('/api/auth/logout', {
      method: 'POST',
      credentials: 'include',
    })
    setUser(null)
  }

  if (checking) return <main className="login"><p>Loading…</p></main>
  if (!user) {
    return (
      <main className="login">
        <form className="login-card" onSubmit={login}>
          <div className="brand brand-dark">🏋️ Shotput MLOps</div>
          <h1>Sign in</h1>
          <label>
            Username
            <input name="username" autoComplete="username" required />
          </label>
          <label>
            Password
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          <button className="primary" type="submit">Sign in</button>
        </form>
      </main>
    )
  }

  return (
    <div className={darkMode ? 'layout dark-theme' : 'layout'}>
      <nav className="sidebar">
        <div className="brand">🏋️ Shotput MLOps</div>
        <div className="current-user">
          <strong>{user.display_name}</strong>
          <span>{user.role}{user.athlete_id ? ` · ${user.athlete_id}` : ''}</span>
        </div>
        <NavLink to="/" end>Overview</NavLink>
        <NavLink to="/attempts">Attempts</NavLink>
        <NavLink to="/log">Video log</NavLink>
        <NavLink to="/compare">Compare</NavLink>
        <NavLink to="/upload">Upload throw</NavLink>
        {user.role !== 'athlete' && <NavLink to="/review">Review queue</NavLink>}
        {user.role === 'admin' && <NavLink to="/admin">Admin</NavLink>}
        <NavLink to="/backlog">Backlog</NavLink>
        <NavLink to="/progress">Progress log</NavLink>
        <button className="logout" type="button" onClick={logout}>Sign out</button>
        <button
          className="theme-toggle"
          type="button"
          aria-pressed={darkMode}
          onClick={() => {
            const nextTheme = !darkMode
            setDarkMode(nextTheme)
            localStorage.setItem('theme', nextTheme ? 'dark' : 'light')
          }}
        >
          {darkMode ? 'Light mode' : 'Dark mode'}
        </button>
      </nav>
      <main className="page">
        {demoMode && (
          <div className="demo-banner">
            Synthetic demo only: example measurements are fictional placeholders, not coaching
            guidance. Do not upload real athlete footage. Uploaded demo videos are temporary and
            may be discarded when the service restarts.
          </div>
        )}
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/backlog" element={<BacklogPage />} />
          <Route path="/attempts" element={<AttemptsPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/review" element={<ReviewQueuePage />} />
          <Route path="/log" element={<VideoLogPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route
            path="/attempts/:athleteId/:sessionId/:technique/:attemptId"
            element={
              <Suspense fallback={<p>Loading attempt review…</p>}>
                <AttemptDetailPage />
              </Suspense>
            }
          />
          <Route path="/progress" element={<ComingSoon title="Progress log" />} />
        </Routes>
      </main>
    </div>
  )
}