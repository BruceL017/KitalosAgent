import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface Memory {
  id: number
  type: string
  scope: string
  content: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export default function Memories() {
  const [memories, setMemories] = useState<Memory[]>([])
  const [loading, setLoading] = useState(true)
  const [typeFilter, setTypeFilter] = useState('')
  const [scopeFilter, setScopeFilter] = useState('')
  const [query, setQuery] = useState('')

  const fetchMemories = () => {
    setLoading(true)
    const params = new URLSearchParams()
    if (typeFilter) params.append('type', typeFilter)
    if (scopeFilter) params.append('scope', scopeFilter)
    if (query) params.append('query', query)
    api.get(`${API_URL}/api/memories?${params.toString()}`)
      .then(res => setMemories(res.data))
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchMemories()
  }, [typeFilter, scopeFilter])

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    fetchMemories()
  }

  const toggleActive = async (id: number, isActive: boolean) => {
    try {
      await api.patch(`${API_URL}/api/memories/${id}`, { is_active: !isActive })
      setMemories(prev => prev.map(m => m.id === id ? { ...m, is_active: !isActive } : m))
    } catch (err) {
      console.error(err)
    }
  }

  const handleDelete = async (id: number) => {
    if (!confirm('Delete this memory?')) return
    try {
      await api.delete(`${API_URL}/api/memories/${id}`)
      setMemories(prev => prev.filter(m => m.id !== id))
    } catch (err) {
      console.error(err)
    }
  }

  const typeColors: Record<string, string> = {
    episodic: '#3498db',
    semantic: '#2ecc71',
    procedural: '#f39c12',
    performance: '#9b59b6',
  }

  return (
    <div>
      <h2>Memories</h2>
      <form onSubmit={handleSearch} style={{
        background: 'white',
        padding: '1rem 1.5rem',
        borderRadius: 8,
        boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
        display: 'flex',
        gap: '1rem',
        flexWrap: 'wrap',
        alignItems: 'center',
        marginBottom: '1.5rem',
      }}>
        <select
          value={typeFilter}
          onChange={e => setTypeFilter(e.target.value)}
          style={{ padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }}
        >
          <option value="">All Types</option>
          <option value="episodic">Episodic</option>
          <option value="semantic">Semantic</option>
          <option value="procedural">Procedural</option>
          <option value="performance">Performance</option>
        </select>
        <input
          type="text"
          placeholder="Scope"
          value={scopeFilter}
          onChange={e => setScopeFilter(e.target.value)}
          style={{ padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd', minWidth: 140 }}
        />
        <input
          type="text"
          placeholder="Search content..."
          value={query}
          onChange={e => setQuery(e.target.value)}
          style={{ padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd', minWidth: 200, flex: 1 }}
        />
        <button type="submit" style={{
          padding: '0.5rem 1rem',
          background: '#e94560',
          color: 'white',
          border: 'none',
          borderRadius: 4,
          cursor: 'pointer',
          fontWeight: 600,
        }}>Search</button>
      </form>

      {loading ? (
        <p>Loading memories...</p>
      ) : (
        <div style={{ display: 'grid', gap: '0.8rem' }}>
          {memories.map(m => (
            <div key={m.id} style={{
              background: 'white',
              padding: '1rem 1.2rem',
              borderRadius: 8,
              boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-start',
              opacity: m.is_active ? 1 : 0.6,
            }}>
              <div style={{ flex: 1 }}>
                <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center', marginBottom: 6 }}>
                  <span style={{
                    padding: '3px 10px',
                    borderRadius: 12,
                    background: typeColors[m.type] || '#999',
                    color: 'white',
                    fontSize: '0.75rem',
                    fontWeight: 600,
                    textTransform: 'uppercase',
                  }}>{m.type}</span>
                  <span style={{ fontSize: '0.8rem', color: '#666' }}>Scope: {m.scope}</span>
                  {!m.is_active && <span style={{ fontSize: '0.75rem', color: '#e74c3c', fontWeight: 600 }}>INACTIVE</span>}
                </div>
                <div style={{ color: '#333', fontSize: '0.95rem', lineHeight: 1.5 }}>{m.content}</div>
                <div style={{ fontSize: '0.75rem', color: '#999', marginTop: 6 }}>
                  Updated: {new Date(m.updated_at).toLocaleString()}
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.5rem', marginLeft: '1rem' }}>
                <button onClick={() => toggleActive(m.id, m.is_active)} style={{
                  padding: '0.4rem 0.8rem',
                  background: m.is_active ? '#f39c12' : '#2ecc71',
                  color: 'white',
                  border: 'none',
                  borderRadius: 4,
                  cursor: 'pointer',
                  fontSize: '0.8rem',
                  fontWeight: 600,
                }}>{m.is_active ? 'Disable' : 'Enable'}</button>
                <button onClick={() => handleDelete(m.id)} style={{
                  padding: '0.4rem 0.8rem',
                  background: '#e74c3c',
                  color: 'white',
                  border: 'none',
                  borderRadius: 4,
                  cursor: 'pointer',
                  fontSize: '0.8rem',
                  fontWeight: 600,
                }}>Delete</button>
              </div>
            </div>
          ))}
          {memories.length === 0 && <p style={{ color: '#999' }}>No memories found.</p>}
        </div>
      )}
    </div>
  )
}
