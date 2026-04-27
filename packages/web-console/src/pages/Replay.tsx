import { useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface TaskEvent {
  id: number
  event_type: string
  payload: any
  sequence_number: number
  parent_event_id: number | null
  created_at: string
}

export default function Replay() {
  const [taskId, setTaskId] = useState('')
  const [events, setEvents] = useState<TaskEvent[]>([])
  const [loading, setLoading] = useState(false)
  const [expanded, setExpanded] = useState<Set<number>>(new Set())

  async function handleReplay() {
    if (!taskId) return
    setLoading(true)
    try {
      const res = await api.get(`${API_URL}/api/events/replay/${taskId}`)
      setEvents(res.data.events || [])
    } catch (err) {
      alert('Failed to load replay')
    } finally {
      setLoading(false)
    }
  }

  const eventTypeColor: Record<string, string> = {
    'task.created': '#3498db',
    'context.retrieved': '#9b59b6',
    'memory.used': '#1abc9c',
    'skill.used': '#f39c12',
    'plan.created': '#2ecc71',
    'approval.requested': '#e67e22',
    'approval.resolved': '#27ae60',
    'tool.called': '#e74c3c',
    'tool.result': '#27ae60',
    'artifact.created': '#2980b9',
    'rollback.plan_created': '#8e44ad',
    'memory.updated': '#16a085',
    'skill.updated': '#d35400',
    'eval.completed': '#2c3e50',
    'task.completed': '#2ecc71',
    'task.failed': '#c0392b',
    'task.paused': '#f39c12',
    'task.resumed': '#3498db',
    'task.cancelled': '#95a5a6',
    'subagent.created': '#1abc9c',
    'subagent.completed': '#2ecc71',
    'reasoning': '#9b59b6',
  }

  function toggleExpand(id: number) {
    const next = new Set(expanded)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setExpanded(next)
  }

  // Build parent-child map
  const childrenMap: Record<number, TaskEvent[]> = {}
  events.forEach(ev => {
    if (ev.parent_event_id) {
      if (!childrenMap[ev.parent_event_id]) childrenMap[ev.parent_event_id] = []
      childrenMap[ev.parent_event_id].push(ev)
    }
  })

  const topLevel = events.filter(e => !e.parent_event_id)

  function renderEvent(ev: TaskEvent, depth: number = 0) {
    const hasChildren = (childrenMap[ev.id] || []).length > 0
    const isExpanded = expanded.has(ev.id)

    return (
      <div key={ev.id} style={{ marginLeft: depth * 24 }}>
        <div
          onClick={() => hasChildren && toggleExpand(ev.id)}
          style={{
            background: 'white',
            padding: '0.7rem 1rem',
            borderRadius: 6,
            boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
            borderLeft: `4px solid ${eventTypeColor[ev.event_type] || '#999'}`,
            marginBottom: 6,
            cursor: hasChildren ? 'pointer' : 'default',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem' }}>{ev.event_type}</span>
            <span style={{ fontSize: '0.75rem', color: '#999' }}>#{ev.sequence_number} · {new Date(ev.created_at).toLocaleTimeString()}</span>
          </div>
          {ev.payload && Object.keys(ev.payload).length > 0 && (
            <pre style={{ margin: '0.4rem 0 0', fontSize: '0.75rem', background: '#f8f9fa', padding: '0.4rem', borderRadius: 4, overflow: 'auto', maxHeight: 150 }}>
              {JSON.stringify(ev.payload, null, 2)}
            </pre>
          )}
        </div>
        {isExpanded && (childrenMap[ev.id] || []).map(child => renderEvent(child, depth + 1))}
      </div>
    )
  }

  return (
    <div>
      <h2>Replay & Debug</h2>
      <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem' }}>
        <input
          type="number"
          placeholder="Task ID"
          value={taskId}
          onChange={e => setTaskId(e.target.value)}
          style={{ padding: '0.6rem', fontSize: '1rem', flex: 1, maxWidth: 300 }}
        />
        <button onClick={handleReplay} disabled={loading} style={{ padding: '0.6rem 1.5rem', background: '#e94560', color: 'white', border: 'none', borderRadius: 6, fontWeight: 600 }}>
          {loading ? 'Loading...' : 'Load Replay'}
        </button>
      </div>

      {events.length > 0 && (
        <div style={{ background: '#f5f7fa', padding: '1rem', borderRadius: 8 }}>
          <div style={{ marginBottom: '1rem', fontWeight: 600 }}>Total Events: {events.length}</div>
          {topLevel.map(ev => renderEvent(ev))}
        </div>
      )}
    </div>
  )
}
