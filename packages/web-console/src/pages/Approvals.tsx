import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface Approval {
  id: number
  task_id: number
  type: string
  title: string
  description: string | null
  status: string
  requested_by: string
  created_at: string
}

export default function Approvals() {
  const [approvals, setApprovals] = useState<Approval[]>([])
  const [loading, setLoading] = useState(true)
  const [processing, setProcessing] = useState<number | null>(null)

  const fetchApprovals = () => {
    setLoading(true)
    api.get(`${API_URL}/api/approvals/pending`)
      .then(res => setApprovals(res.data))
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchApprovals()
  }, [])

  const handleAction = async (id: number, action: 'approve' | 'reject') => {
    setProcessing(id)
    try {
      await api.post(`${API_URL}/api/approvals/${id}/${action}`)
      setApprovals(prev => prev.filter(a => a.id !== id))
    } catch (err) {
      console.error(err)
      alert(`${action} failed`)
    } finally {
      setProcessing(null)
    }
  }

  return (
    <div>
      <h2>Pending Approvals</h2>
      {loading ? (
        <p>Loading approvals...</p>
      ) : (
        <div style={{ display: 'grid', gap: '0.8rem' }}>
          {approvals.map(a => (
            <div key={a.id} style={{
              background: 'white',
              padding: '1.2rem',
              borderRadius: 8,
              boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <div style={{ flex: 1 }}>
                  <div style={{ fontWeight: 600, fontSize: '1.05rem', color: '#1a1a2e' }}>{a.title}</div>
                  <div style={{ color: '#666', fontSize: '0.9rem', marginTop: 4 }}>{a.description || 'No description'}</div>
                  <div style={{ display: 'flex', gap: '1rem', marginTop: 8, fontSize: '0.8rem', color: '#999' }}>
                    <span>Type: {a.type}</span>
                    <span>Task #{a.task_id}</span>
                    <span>Requested by: {a.requested_by}</span>
                    <span>{new Date(a.created_at).toLocaleString()}</span>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', marginLeft: '1rem' }}>
                  <button
                    onClick={() => handleAction(a.id, 'approve')}
                    disabled={processing === a.id}
                    style={{
                      padding: '0.5rem 1rem',
                      background: processing === a.id ? '#ccc' : '#2ecc71',
                      color: 'white',
                      border: 'none',
                      borderRadius: 4,
                      cursor: processing === a.id ? 'not-allowed' : 'pointer',
                      fontWeight: 600,
                      fontSize: '0.85rem',
                    }}
                  >Approve</button>
                  <button
                    onClick={() => handleAction(a.id, 'reject')}
                    disabled={processing === a.id}
                    style={{
                      padding: '0.5rem 1rem',
                      background: processing === a.id ? '#ccc' : '#e74c3c',
                      color: 'white',
                      border: 'none',
                      borderRadius: 4,
                      cursor: processing === a.id ? 'not-allowed' : 'pointer',
                      fontWeight: 600,
                      fontSize: '0.85rem',
                    }}
                  >Reject</button>
                </div>
              </div>
            </div>
          ))}
          {approvals.length === 0 && (
            <div style={{ background: 'white', padding: '2rem', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.06)', textAlign: 'center', color: '#999' }}>
              No pending approvals.
            </div>
          )}
        </div>
      )}
    </div>
  )
}
