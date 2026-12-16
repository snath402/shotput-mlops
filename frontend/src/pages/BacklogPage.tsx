import { useState } from 'react'
import { useApi } from '../api'

type Task = { Summary: string; Priority: string; Status: string; Labels: string }

export default function BacklogPage() {
  const { data, error } = useApi<Task[]>('/api/backlog')
  const [filter, setFilter] = useState('All')
  if (error) return <p className="error">Could not load backlog: {error}</p>
  if (!data) return <p>Loading…</p>

  const shown = filter === 'All' ? data : data.filter((task) => task.Status === filter)

  return (
    <>
      <h1>Backlog</h1>
      <div className="filters">
        {['All', 'To Do', 'Done'].map((option) => (
          <button
            key={option}
            className={option === filter ? 'chip chip-active' : 'chip'}
            onClick={() => setFilter(option)}
          >
            {option}
          </button>
        ))}
      </div>
      <table className="table">
        <thead><tr><th>Task</th><th>Priority</th><th>Status</th><th>Labels</th></tr></thead>
        <tbody>
          {shown.map((task) => (
            <tr key={task.Summary}>
              <td>{task.Summary}</td>
              <td>{task.Priority}</td>
              <td><span className={`status status-${task.Status === 'Done' ? 'done' : 'todo'}`}>{task.Status}</span></td>
              <td className="muted">{task.Labels}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}