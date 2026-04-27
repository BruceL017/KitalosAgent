import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'
const AGENT_URL = import.meta.env.VITE_AGENT_URL || 'http://localhost:8000'

export default function TaskCreate() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState('medium')
  const [objective, setObjective] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setError('')

    try {
      const res = await api.post(`${API_URL}/api/tasks`, {
        title,
        description,
        priority,
        goal: { objective, parameters: {} },
        context: {},
        created_by: 1,
      })

      const task = res.data

      // Trigger agent runtime execution
      try {
        await api.post(`${AGENT_URL}/api/tasks/${task.id}/execute`)
      } catch (err) {
        console.warn('Agent runtime trigger failed, task may be picked up by polling:', err)
      }

      navigate(`/tasks/${task.id}`)
    } catch (err: any) {
      setError(err.response?.data?.error || err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div>
      <h2>Create New Task</h2>
      {error && <div style={{ color: '#e74c3c', marginBottom: '1rem' }}>{error}</div>}
      <form onSubmit={handleSubmit} style={{
        background: 'white',
        padding: '2rem',
        borderRadius: 8,
        boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
        display: 'grid',
        gap: '1.2rem',
      }}>
        <div>
          <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Title</label>
          <input
            type="text"
            value={title}
            onChange={e => setTitle(e.target.value)}
            required
            style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }}
          />
        </div>

        <div>
          <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Description</label>
          <textarea
            value={description}
            onChange={e => setDescription(e.target.value)}
            rows={3}
            style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }}
          />
        </div>

        <div>
          <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Priority</label>
          <select
            value={priority}
            onChange={e => setPriority(e.target.value)}
            style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }}
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
        </div>

        <div>
          <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Objective (Goal)</label>
          <textarea
            value={objective}
            onChange={e => setObjective(e.target.value)}
            rows={2}
            placeholder="e.g. Generate competitor research report"
            style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }}
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          style={{
            padding: '0.8rem 1.5rem',
            background: submitting ? '#ccc' : '#e94560',
            color: 'white',
            border: 'none',
            borderRadius: 6,
            fontSize: '1rem',
            fontWeight: 600,
            cursor: submitting ? 'not-allowed' : 'pointer',
          }}
        >
          {submitting ? 'Creating...' : 'Create & Execute Task'}
        </button>
      </form>
    </div>
  )
}
