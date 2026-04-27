import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface Task {
  id: number
  title: string
  description: string | null
  status: string
  priority: string
  created_at: string
  updated_at: string
}

export default function Dashboard() {
  const navigate = useNavigate()
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [stats, setStats] = useState({ total: 0, running: 0, pendingApproval: 0, recentlyCompleted: 0 })

  useEffect(() => {
    setLoading(true)
    api.get(`${API_URL}/api/tasks?limit=20`)
      .then(res => {
        const all = res.data as Task[]
        setTasks(all)
        const total = all.length
        const running = all.filter((t: Task) => ['planning','executing','updating_memory','updating_skill','evaluating','retrying'].includes(t.status)).length
        const pendingApproval = all.filter((t: Task) => t.status === 'waiting_approval').length
        const recentlyCompleted = all.filter((t: Task) => t.status === 'completed').length
        setStats({ total, running, pendingApproval, recentlyCompleted })
      })
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }, [])

  const statusColor: Record<string, string> = {
    pending: '#f39c12',
    planning: '#9b59b6',
    executing: '#3498db',
    waiting_approval: '#e67e22',
    updating_memory: '#1abc9c',
    updating_skill: '#f39c12',
    evaluating: '#2c3e50',
    retrying: '#e74c3c',
    completed: '#2ecc71',
    failed: '#e74c3c',
    paused: '#95a5a6',
    cancelled: '#95a5a6',
  }

  const StatCard = ({ label, value, color }: { label: string; value: number; color: string }) => (
    <div style={{
      background: 'white',
      padding: '1.2rem',
      borderRadius: 8,
      boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
      textAlign: 'center',
      flex: 1,
      minWidth: 140,
    }}>
      <div style={{ fontSize: '1.8rem', fontWeight: 700, color }}>{value}</div>
      <div style={{ fontSize: '0.85rem', color: '#666', marginTop: 4 }}>{label}</div>
    </div>
  )

  return (
    <div>
      <h2>Task Dashboard</h2>

      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '1.5rem' }}>
        <StatCard label="Total Tasks" value={stats.total} color="#1a1a2e" />
        <StatCard label="Running" value={stats.running} color="#3498db" />
        <StatCard label="Pending Approval" value={stats.pendingApproval} color="#e67e22" />
        <StatCard label="Recently Completed" value={stats.recentlyCompleted} color="#2ecc71" />
      </div>

      <div style={{ display: 'flex', gap: '0.8rem', marginBottom: '1.5rem' }}>
        <button onClick={() => navigate('/tasks/new')} style={{
          padding: '0.6rem 1.2rem',
          background: '#e94560',
          color: 'white',
          border: 'none',
          borderRadius: 6,
          cursor: 'pointer',
          fontWeight: 600,
          fontSize: '0.9rem',
        }}>+ New Task</button>
        <button onClick={() => navigate('/approvals')} style={{
          padding: '0.6rem 1.2rem',
          background: '#1a1a2e',
          color: 'white',
          border: 'none',
          borderRadius: 6,
          cursor: 'pointer',
          fontWeight: 600,
          fontSize: '0.9rem',
        }}>View Approvals</button>
      </div>

      {loading ? (
        <p>Loading tasks...</p>
      ) : (
        <div style={{ display: 'grid', gap: '1rem' }}>
          {tasks.map(task => (
            <div key={task.id} style={{
              background: 'white',
              padding: '1.2rem',
              borderRadius: 8,
              boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}>
              <div>
                <Link to={`/tasks/${task.id}`} style={{ fontWeight: 600, fontSize: '1.1rem', color: '#1a1a2e', textDecoration: 'none' }}>
                  #{task.id} {task.title}
                </Link>
                <div style={{ color: '#666', fontSize: '0.9rem', marginTop: 4 }}>
                  {task.description || 'No description'}
                </div>
                <div style={{ fontSize: '0.8rem', color: '#999', marginTop: 6 }}>
                  Created: {new Date(task.created_at).toLocaleString()}
                </div>
              </div>
              <div style={{ textAlign: 'right' }}>
                <span style={{
                  display: 'inline-block',
                  padding: '4px 12px',
                  borderRadius: 12,
                  background: statusColor[task.status] || '#999',
                  color: 'white',
                  fontSize: '0.8rem',
                  fontWeight: 600,
                  textTransform: 'uppercase',
                }}>
                  {task.status}
                </span>
                <div style={{ fontSize: '0.8rem', color: '#999', marginTop: 6 }}>
                  Priority: {task.priority}
                </div>
              </div>
            </div>
          ))}
          {tasks.length === 0 && <p>No tasks yet. <Link to="/tasks/new">Create one</Link></p>}
        </div>
      )}
    </div>
  )
}
