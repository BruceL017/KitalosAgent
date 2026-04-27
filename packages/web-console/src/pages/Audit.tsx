import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface AuditEvent {
  id: number
  task_id: number
  event_type: string
  payload: any
  sequence_number: number
  created_at: string
  task_title?: string
  task_status?: string
  tool_name?: string
  tool_risk_level?: string
}

export default function Audit() {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [filters, setFilters] = useState({
    task_id: '',
    event_type: '',
    tool_name: '',
    risk_level: '',
    environment: '',
    status: '',
  })
  const [loading, setLoading] = useState(false)

  async function fetchEvents() {
    setLoading(true)
    try {
      const params: any = { limit: 100 }
      if (filters.task_id) params.task_id = filters.task_id
      if (filters.event_type) params.event_type = filters.event_type
      if (filters.tool_name) params.tool_name = filters.tool_name
      if (filters.risk_level) params.risk_level = filters.risk_level
      if (filters.environment) params.environment = filters.environment
      if (filters.status) params.status = filters.status

      const res = await api.get(`${API_URL}/api/audit/events`, { params })
      setEvents(res.data)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchEvents()
  }, [])

  function exportJson() {
    const params = new URLSearchParams()
    if (filters.task_id) params.set('task_id', filters.task_id)
    if (filters.event_type) params.set('event_type', filters.event_type)
    if (filters.tool_name) params.set('tool_name', filters.tool_name)
    if (filters.risk_level) params.set('risk_level', filters.risk_level)
    if (filters.environment) params.set('environment', filters.environment)
    if (filters.status) params.set('status', filters.status)
    window.open(`${API_URL}/api/audit/export/json?${params.toString()}`, '_blank')
  }

  function exportCsv() {
    const params = new URLSearchParams()
    if (filters.task_id) params.set('task_id', filters.task_id)
    if (filters.event_type) params.set('event_type', filters.event_type)
    if (filters.tool_name) params.set('tool_name', filters.tool_name)
    if (filters.risk_level) params.set('risk_level', filters.risk_level)
    if (filters.environment) params.set('environment', filters.environment)
    if (filters.status) params.set('status', filters.status)
    window.open(`${API_URL}/api/audit/export/csv?${params.toString()}`, '_blank')
  }

  const eventTypeColor: Record<string, string> = {
    'task.created': '#3498db',
    'context.retrieved': '#9b59b6',
    'memory.used': '#1abc9c',
    'skill.used': '#f39c12',
    'plan.created': '#2ecc71',
    'approval.requested': '#e67e22',
    'tool.called': '#e74c3c',
    'tool.result': '#27ae60',
    'artifact.created': '#2980b9',
    'rollback.plan_created': '#8e44ad',
    'rollback.executed': '#c0392b',
    'memory.updated': '#16a085',
    'skill.updated': '#d35400',
    'eval.completed': '#2c3e50',
    'task.completed': '#2ecc71',
    'task.failed': '#c0392b',
  }

  return (
    <div>
      <h2>Audit Log</h2>
      <div style={{
        background: 'white',
        padding: '1rem',
        borderRadius: 8,
        boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
        marginBottom: '1.5rem',
      }}>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.8rem' }}>
          <input placeholder="Task ID" value={filters.task_id} onChange={e => setFilters({ ...filters, task_id: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <input placeholder="Event type" value={filters.event_type} onChange={e => setFilters({ ...filters, event_type: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <input placeholder="Tool name" value={filters.tool_name} onChange={e => setFilters({ ...filters, tool_name: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <input placeholder="Risk level" value={filters.risk_level} onChange={e => setFilters({ ...filters, risk_level: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <input placeholder="Environment" value={filters.environment} onChange={e => setFilters({ ...filters, environment: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <input placeholder="Task status" value={filters.status} onChange={e => setFilters({ ...filters, status: e.target.value })} style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid #ddd' }} />
          <button onClick={fetchEvents} style={{ padding: '0.4rem 1rem', background: '#3498db', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer' }}>Search</button>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button onClick={exportJson} style={{ padding: '0.3rem 0.8rem', background: '#2ecc71', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem' }}>Export JSON</button>
          <button onClick={exportCsv} style={{ padding: '0.3rem 0.8rem', background: '#1a1a2e', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem' }}>Export CSV</button>
        </div>
      </div>

      {loading && <p>Loading...</p>}
      <div style={{ display: 'grid', gap: '0.5rem' }}>
        {events.map(ev => (
          <div key={ev.id} style={{
            background: 'white',
            padding: '0.8rem 1rem',
            borderRadius: 6,
            boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
            borderLeft: `4px solid ${eventTypeColor[ev.event_type] || '#999'}`,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem' }}>{ev.event_type}</span>
              <span style={{ fontSize: '0.75rem', color: '#999' }}>
                Task #{ev.task_id} · #{ev.sequence_number} · {new Date(ev.created_at).toLocaleString()}
              </span>
            </div>
            {ev.task_title && (
              <div style={{ fontSize: '0.8rem', color: '#666', marginTop: 2 }}>
                {ev.task_title} {ev.task_status ? `(${ev.task_status})` : ''}
              </div>
            )}
            {ev.tool_name && (
              <div style={{ fontSize: '0.8rem', color: '#666' }}>
                Tool: {ev.tool_name} {ev.tool_risk_level ? `· Risk: ${ev.tool_risk_level}` : ''}
              </div>
            )}
            {ev.payload && Object.keys(ev.payload).length > 0 && (
              <pre style={{
                margin: '0.4rem 0 0',
                fontSize: '0.75rem',
                background: '#f8f9fa',
                padding: '0.5rem',
                borderRadius: 4,
                overflow: 'auto',
                maxHeight: 150,
              }}>
                {JSON.stringify(ev.payload, null, 2)}
              </pre>
            )}
          </div>
        ))}
        {events.length === 0 && !loading && <p style={{ color: '#999' }}>No audit events found.</p>}
      </div>
    </div>
  )
}
