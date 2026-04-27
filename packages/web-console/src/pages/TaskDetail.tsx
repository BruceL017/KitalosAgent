import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'
const WS_URL = API_URL.replace(/^http/, 'ws')

interface Task {
  id: number
  title: string
  description: string | null
  status: string
  priority: string
  goal: any
  result: any
  created_at: string
  started_at: string | null
  completed_at: string | null
}

interface TaskEvent {
  id: number
  event_type: string
  payload: any
  sequence_number: number
  created_at: string
}

interface ToolCall {
  id: number
  tool_name: string
  risk_level: string
  status: string
  input_params: any
  output_result: any
  execution_time_ms: number | null
  created_at: string
}

interface RollbackPlan {
  id: number
  strategy: string
  status: string
  plan_payload: any
  created_at: string
}

export default function TaskDetail() {
  const { id } = useParams<{ id: string }>()
  const [task, setTask] = useState<Task | null>(null)
  const [events, setEvents] = useState<TaskEvent[]>([])
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([])
  const [rollbackPlans, setRollbackPlans] = useState<RollbackPlan[]>([])
  const [loading, setLoading] = useState(true)

  async function fetchData() {
    try {
      const [taskRes, eventsRes, toolsRes, rollbackRes] = await Promise.all([
        api.get(`${API_URL}/api/tasks/${id}`),
        api.get(`${API_URL}/api/events/task/${id}`),
        api.get(`${API_URL}/api/toolcalls/task/${id}`).catch(() => ({ data: [] })),
        api.get(`${API_URL}/api/rollback/task/${id}`).catch(() => ({ data: [] })),
      ])
      setTask(taskRes.data)
      setEvents(eventsRes.data)
      setToolCalls(toolsRes.data)
      setRollbackPlans(rollbackRes.data)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
    // WebSocket for real-time events via Redis pub/sub
    const ws = new WebSocket(`${WS_URL}/api/tasks/ws/updates`)
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (data.task_id === Number(id)) {
          setEvents(prev => {
            // Avoid duplicates
            if (prev.some(e => e.sequence_number === data.sequence_number)) return prev
            return [...prev, {
              id: Date.now(),
              event_type: data.event_type,
              payload: data.payload,
              sequence_number: data.sequence_number,
              created_at: new Date().toISOString(),
            }]
          })
        }
      } catch (e) {
        console.error('WebSocket message parse error:', e)
      }
    }
    ws.onerror = (err) => {
      console.error('WebSocket error:', err)
    }
    // Fallback polling if WebSocket fails
    const interval = setInterval(fetchData, 5000)
    return () => {
      ws.close()
      clearInterval(interval)
    }
  }, [id])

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
    'memory.updated': '#16a085',
    'skill.updated': '#d35400',
    'eval.completed': '#2c3e50',
    'task.completed': '#2ecc71',
    'task.failed': '#c0392b',
  }

  if (loading) return <p>Loading task...</p>
  if (!task) return <p>Task not found</p>

  return (
    <div>
      <h2>Task #{task.id}: {task.title}</h2>
      <div style={{
        background: 'white',
        padding: '1.5rem',
        borderRadius: 8,
        boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
        marginBottom: '1.5rem',
      }}>
        <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '0.8rem' }}>
          <span style={{
            padding: '4px 12px',
            borderRadius: 12,
            background: task.status === 'completed' ? '#2ecc71' : task.status === 'failed' ? '#e74c3c' : task.status === 'waiting_approval' ? '#e67e22' : task.status === 'updating_memory' ? '#1abc9c' : task.status === 'updating_skill' ? '#f39c12' : task.status === 'evaluating' ? '#2c3e50' : '#3498db',
            color: 'white',
            fontSize: '0.8rem',
            fontWeight: 600,
            textTransform: 'uppercase',
          }}>
            {task.status}
          </span>
          <span style={{ color: '#666', fontSize: '0.9rem' }}>Priority: {task.priority}</span>
          <span style={{ color: '#666', fontSize: '0.9rem' }}>Created: {new Date(task.created_at).toLocaleString()}</span>
        </div>
        <p style={{ color: '#444', lineHeight: 1.6 }}>{task.description || 'No description'}</p>
        {task.goal?.objective && (
          <div style={{ marginTop: '0.8rem', padding: '0.8rem', background: '#f8f9fa', borderRadius: 4 }}>
            <strong>Objective:</strong> {task.goal.objective}
          </div>
        )}
        {task.result && Object.keys(task.result).length > 0 && (
          <div style={{ marginTop: '0.8rem', padding: '0.8rem', background: '#e8f5e9', borderRadius: 4 }}>
            <strong>Result:</strong>
            <pre style={{ margin: '0.4rem 0 0', fontSize: '0.85rem', overflow: 'auto' }}>{JSON.stringify(task.result, null, 2)}</pre>
          </div>
        )}
      </div>

      <h3>Event Log ({events.length} events)</h3>
      <div style={{ display: 'grid', gap: '0.6rem' }}>
        {events.map(ev => (
          <div key={ev.id} style={{
            background: 'white',
            padding: '0.8rem 1rem',
            borderRadius: 6,
            boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
            borderLeft: `4px solid ${eventTypeColor[ev.event_type] || '#999'}`,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#1a1a2e' }}>
                {ev.event_type}
              </span>
              <span style={{ fontSize: '0.75rem', color: '#999' }}>
                #{ev.sequence_number} · {new Date(ev.created_at).toLocaleTimeString()}
              </span>
            </div>
            {ev.payload && Object.keys(ev.payload).length > 0 && (
              <pre style={{
                margin: '0.4rem 0 0',
                fontSize: '0.75rem',
                background: '#f8f9fa',
                padding: '0.5rem',
                borderRadius: 4,
                overflow: 'auto',
                maxHeight: 200,
              }}>
                {JSON.stringify(ev.payload, null, 2)}
              </pre>
            )}
          </div>
        ))}
        {events.length === 0 && <p style={{ color: '#999' }}>No events yet. Task may still be pending.</p>}
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', marginTop: '1.5rem', flexWrap: 'wrap' }}>
        <button onClick={() => api.post(`${API_URL.replace('/api', '')}/api/tasks/${id}/pause`).then(fetchData)} style={{
          padding: '0.4rem 0.8rem', background: '#f39c12', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem'
        }}>Pause</button>
        <button onClick={() => api.post(`${API_URL.replace('/api', '')}/api/tasks/${id}/resume`).then(fetchData)} style={{
          padding: '0.4rem 0.8rem', background: '#3498db', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem'
        }}>Resume</button>
        <button onClick={() => api.post(`${API_URL.replace('/api', '')}/api/tasks/${id}/cancel`).then(fetchData)} style={{
          padding: '0.4rem 0.8rem', background: '#e74c3c', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem'
        }}>Cancel</button>
        <button onClick={() => window.location.href = `/replay`} style={{
          padding: '0.4rem 0.8rem', background: '#1a1a2e', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.8rem'
        }}>View Replay</button>
      </div>

      <h3 style={{ marginTop: '2rem' }}>Tool Calls ({toolCalls.length})</h3>
      <div style={{ display: 'grid', gap: '0.6rem' }}>
        {toolCalls.map(tc => (
          <div key={tc.id} style={{
            background: 'white',
            padding: '0.8rem 1rem',
            borderRadius: 6,
            boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
            borderLeft: `4px solid ${tc.status === 'success' ? '#2ecc71' : tc.status === 'failed' ? '#e74c3c' : '#3498db'}`,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#1a1a2e' }}>
                {tc.tool_name}
              </span>
              <span style={{ fontSize: '0.75rem', color: '#999' }}>
                Risk: {tc.risk_level} · {tc.execution_time_ms ? `${tc.execution_time_ms}ms` : 'running'}
              </span>
            </div>
            {tc.input_params && (
              <div style={{ marginTop: 6, fontSize: '0.8rem', color: '#666' }}>
                Input: <code>{JSON.stringify(tc.input_params)}</code>
              </div>
            )}
            {tc.output_result && (
              <div style={{ marginTop: 4, fontSize: '0.8rem', color: '#666' }}>
                Output: <code>{JSON.stringify(tc.output_result)}</code>
              </div>
            )}
          </div>
        ))}
        {toolCalls.length === 0 && <p style={{ color: '#999' }}>No tool calls yet.</p>}
      </div>

      <h3 style={{ marginTop: '2rem' }}>Rollback Plans ({rollbackPlans.length})</h3>
      <div style={{ display: 'grid', gap: '0.6rem' }}>
        {rollbackPlans.map(rp => (
          <div key={rp.id} style={{
            background: 'white', padding: '0.8rem 1rem', borderRadius: 6, boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
            borderLeft: `4px solid ${rp.status === 'executed' ? '#e74c3c' : '#8e44ad'}`
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 600, fontSize: '0.9rem' }}>{rp.strategy}</span>
              <span style={{ fontSize: '0.75rem', color: '#999' }}>{rp.status}</span>
            </div>
            <pre style={{ margin: '0.4rem 0 0', fontSize: '0.75rem', background: '#f8f9fa', padding: '0.4rem', borderRadius: 4, overflow: 'auto' }}>
              {JSON.stringify(rp.plan_payload, null, 2)}
            </pre>
            {rp.status === 'active' && (
              <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem' }}>
                <button onClick={() => api.post(`${API_URL}/api/rollback/${rp.id}/dry-run`).then(() => alert('Dry-run complete'))} style={{
                  padding: '0.3rem 0.6rem', background: '#95a5a6', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.75rem'
                }}>Dry-run</button>
                <button onClick={() => api.post(`${API_URL}/api/rollback/${rp.id}/execute`).then(fetchData)} style={{
                  padding: '0.3rem 0.6rem', background: '#e74c3c', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: '0.75rem'
                }}>Execute</button>
              </div>
            )}
          </div>
        ))}
        {rollbackPlans.length === 0 && <p style={{ color: '#999' }}>No rollback plans.</p>}
      </div>
    </div>
  )
}
