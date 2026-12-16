import { NavLink, Route, Routes } from 'react-router'
import './App.css'
import OverviewPage from './pages/OverviewPage'
import BacklogPage from './pages/BacklogPage'
import AttemptsPage from './pages/AttemptsPage'
import AttemptDetailPage from './pages/AttemptDetailPage'

function ComingSoon({ title }: { title: string }) {
  return <><h1>{title}</h1><p className="muted">Coming next.</p></>
}

export default function App() {
  return (
    <div className="layout">
      <nav className="sidebar">
        <div className="brand">🏋️ Shotput MLOps</div>
        <NavLink to="/" end>Overview</NavLink>
        <NavLink to="/backlog">Backlog</NavLink>
        <NavLink to="/attempts">Attempts</NavLink>
        <NavLink to="/progress">Progress log</NavLink>
      </nav>
      <main className="page">
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/backlog" element={<BacklogPage />} />
          <Route path="/attempts" element={<AttemptsPage />} />
          <Route
            path="/attempts/:athleteId/:sessionId/:technique/:attemptId"
            element={<AttemptDetailPage />}
          />
          <Route path="/progress" element={<ComingSoon title="Progress log" />} />
        </Routes>
      </main>
    </div>
  )
}