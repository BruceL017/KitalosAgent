import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface Session {
  id: number
  title: string
  status: string
  created_at: string
  updated_at: string
}

interface SessionMessage {
  id: number
  role: string
  content: string
  created_at: string
}

interface SessionTask {
  id: number
  title: string
  status: string
  priority: string
  created_at: string
}

function SessionList() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [loading, setLoading] = useState(true)
  const [newTitle, setNewTitle] = useState('')

  useEffect(() => {
    api.get(`${API_URL}/api/sessions?limit=50`)
      .then(res => setSessions(res.data))
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  async function createSession() {
    const res = await api.post(`${API_URL}/api/sessions`, {
      title: newTitle || 'New Session',
    })
    setSessions([res.data, ...sessions])
    setNewTitle('')
  }

  if (loading) return <p>Loading sessions...</p>

  return (
    <div>
      <h2>Sessions</h2>
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
        <input
          value={newTitle}
          onChange={e => setNewTitle(e.target.value)}
          placeholder="Session title..."
          style={{ padding: '0.5rem 0.8rem', borderRadius: 4, border: '1px solid #ddd', flex: 1 }}
        />
        <button onClick={createSession} style={{
          padding: '0.5rem 1rem', background: '#e94560', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontWeight: 600
        }}>Create</button>
      </div>
      <div style={{ display: 'grid', gap: '0.8rem' }}>
        {sessions.map(s => (
          <div key={s.id} style={{
            background: 'white', padding: '1rem', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.06)', display: 'flex', justifyContent: 'space-between', alignItems: 'center'
          }}>
            <div>
              <Link to={`/sessions/${s.id}`} style={{ fontWeight: 600, color: '#1a1a2e', textDecoration: 'none' }}>
                #{s.id} {s.title}
              </Link>
              <div style={{ fontSize: '0.8rem', color: '#999', marginTop: 4 }}>
                {s.status} · Updated {new Date(s.updated_at).toLocaleString()}
              </div>
            </div>
          </div>
        ))}
        {sessions.length === 0 && <p>No sessions yet.</p>}
      </div>
    </div>
  )
}

function SessionDetail() {
  const { id } = useParams<{ id: string }>()
  const [session, setSession] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [newMessage, setNewMessage] = useState('')

  async function fetchSession() {
    const res = await api.get(`${API_URL}/api/sessions/${id}`)
    setSession(res.data)
    setLoading(false)
  }

  useEffect(() => {
    fetchSession()
    const interval = setInterval(fetchSession, 5000)
    return () => clearInterval(interval)
  }, [id])

  async function sendMessage() {
    if (!newMessage.trim()) return
    await api.post(`${API_URL}/api/sessions/${id}/messages`, {
      role: 'user', content: newMessage,
    })
    setNewMessage('')
    fetchSession()
  }

  async function createTask() {
    const title = prompt('Task title:')
    if (!title) return
    await api.post(`${API_URL}/api/sessions/${id}/tasks`, {
      title, goal: { objective: title }, priority: 'medium',
    })
    fetchSession()
  }

  if (loading) return <p>Loading session...</p>
  if (!session) return <p>Session not found</p>

  return (
    <div>
      <h2>Session #{session.id}: {session.title}</h2>
      <div style={{ display: 'flex', gap: '0.8rem', marginBottom: '1.5rem' }}>
        <button onClick={createTask} style={{
          padding: '0.5rem 1rem', background: '#1a1a2e', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontWeight: 600
        }}>+ New Task</button>
      </div>

      <h3>Messages ({session.messages?.length || 0})</h3>
      <div style={{ display: 'grid', gap: '0.5rem', marginBottom: '1rem' }}>
        {session.messages?.map((m: SessionMessage) => (
          <div key={m.id} style={{
            background: m.role === 'user' ? '#e3f2fd' : m.role === 'assistant' ? '#f3e5f5' : '#fff',
            padding: '0.6rem 1rem', borderRadius: 6, borderLeft: `3px solid ${m.role === 'user' ? '#2196f3' : m.role === 'assistant' ? '#9c27b0' : '#999'}`
          }}>
            <div style={{ fontSize: '0.75rem', color: '#666', fontWeight: 600, textTransform: 'uppercase' }}>{m.role}</div>
            <div style={{ fontSize: '0.9rem', color: '#333', marginTop: 2, whiteSpace: 'pre-wrap' }}>{m.content}</div>
          </div>
        ))}
      </div>
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '2rem' }}>
        <input
          value={newMessage}
          onChange={e => setNewMessage(e.target.value)}
          placeholder="Type a message..."
          style={{ padding: '0.5rem 0.8rem', borderRadius: 4, border: '1px solid #ddd', flex: 1 }}
          onKeyDown={e => e.key === 'Enter' && sendMessage()}
        />
        <button onClick={sendMessage} style={{
          padding: '0.5rem 1rem', background: '#e94560', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer'
        }}>Send</button>
      </div>

      <h3>Tasks ({session.tasks?.length || 0})</h3>
      <div style={{ display: 'grid', gap: '0.6rem' }}>
        {session.tasks?.map((t: SessionTask) => (
          <div key={t.id} style={{
            background: 'white', padding: '0.8rem 1rem', borderRadius: 6, boxShadow: '0 1px 4px rgba(0,0,0,0.04)', display: 'flex', justifyContent: 'space-between', alignItems: 'center'
          }}>
            <Link to={`/tasks/${t.id}`} style={{ fontWeight: 600, color: '#1a1a2e', textDecoration: 'none' }}>
              #{t.id} {t.title}
            </Link>
            <span style={{
              padding: '2px 8px', borderRadius: 10, background: t.status === 'completed' ? '#2ecc71' : t.status === 'failed' ? '#e74c3c' : '#3498db',
              color: 'white', fontSize: '0.75rem', fontWeight: 600
            }}>{t.status}</span>
          </div>
        ))}
        {(!session.tasks || session.tasks.length === 0) && <p style={{ color: '#999' }}>No tasks in this session.</p>}
      </div>
    </div>
  )
}

export default function Sessions() {
  const { id } = useParams<{ id: string }>()
  if (id) return <SessionDetail />
  return <SessionList />
}
