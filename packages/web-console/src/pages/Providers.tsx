import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface Provider {
  id: number
  provider: string
  base_url: string
  default_model: string
  priority: number
  is_active: boolean
  config: any
  created_at: string
  updated_at: string
}

interface ProviderHealth {
  provider: string
  configured: boolean
  ok: boolean
  latency_ms: number | null
  error: string | null
}

export default function Providers() {
  const [providers, setProviders] = useState<Provider[]>([])
  const [health, setHealth] = useState<ProviderHealth[]>([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [editingProvider, setEditingProvider] = useState<Provider | null>(null)

  const [name, setName] = useState('')
  const [type, setType] = useState('')
  const [configJson, setConfigJson] = useState('{}')

  const fetchProviders = () => {
    setLoading(true)
    Promise.all([
      api.get(`${API_URL}/api/providers`),
      api.get(`${API_URL}/api/providers/status`).catch(() => ({ data: { providers: [] } })),
    ])
      .then(([providersRes, healthRes]) => {
        setProviders(providersRes.data)
        setHealth(healthRes.data.providers || [])
      })
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchProviders()
    const interval = setInterval(fetchProviders, 10000)
    return () => clearInterval(interval)
  }, [])

  const resetForm = () => {
    setName('')
    setType('')
    setConfigJson('{}')
    setShowForm(false)
    setEditingProvider(null)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      let config = {}
      try {
        config = JSON.parse(configJson)
      } catch {
        alert('Invalid JSON in config')
        setSubmitting(false)
        return
      }
      const payload = {
        provider: name,
        api_key_encrypted: 'sk-mock-key',
        base_url: '',
        default_model: type,
        priority: 10,
        config,
      }
      if (editingProvider) {
        await api.patch(`${API_URL}/api/providers/${editingProvider.id}`, { is_active: true, priority: 10 })
      } else {
        await api.post(`${API_URL}/api/providers`, payload)
      }
      resetForm()
      fetchProviders()
    } catch (err: any) {
      alert(err.response?.data?.error || err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const toggleActive = async (id: number, isActive: boolean) => {
    try {
      await api.patch(`${API_URL}/api/providers/${id}`, { is_active: !isActive })
      setProviders(prev => prev.map(p => p.id === id ? { ...p, is_active: !isActive } : p))
    } catch (err) {
      console.error(err)
    }
  }

  const startEdit = (p: Provider) => {
    setEditingProvider(p)
    setName(p.provider)
    setType(p.default_model || '')
    setConfigJson(JSON.stringify(p.config || {}, null, 2))
    setShowForm(true)
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <h2 style={{ margin: 0 }}>Providers</h2>
        <button onClick={() => { resetForm(); setShowForm(true) }} style={{
          padding: '0.5rem 1rem',
          background: '#e94560',
          color: 'white',
          border: 'none',
          borderRadius: 4,
          cursor: 'pointer',
          fontWeight: 600,
        }}>Add Provider</button>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} style={{
          background: 'white',
          padding: '1.5rem',
          borderRadius: 8,
          boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
          display: 'grid',
          gap: '1rem',
          marginBottom: '1.5rem',
        }}>
          <div>
            <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Name</label>
            <input type="text" value={name} onChange={e => setName(e.target.value)} required
              style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }} />
          </div>
          <div>
            <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Type</label>
            <input type="text" value={type} onChange={e => setType(e.target.value)} required placeholder="e.g. openai, anthropic"
              style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '1rem' }} />
          </div>
          <div>
            <label style={{ display: 'block', marginBottom: 6, fontWeight: 500 }}>Config (JSON)</label>
            <textarea value={configJson} onChange={e => setConfigJson(e.target.value)} rows={5} required
              style={{ width: '100%', padding: '0.6rem', borderRadius: 4, border: '1px solid #ddd', fontSize: '0.9rem', fontFamily: 'monospace' }} />
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button type="submit" disabled={submitting} style={{
              padding: '0.6rem 1.2rem',
              background: submitting ? '#ccc' : '#e94560',
              color: 'white',
              border: 'none',
              borderRadius: 4,
              cursor: submitting ? 'not-allowed' : 'pointer',
              fontWeight: 600,
            }}>{submitting ? 'Saving...' : (editingProvider ? 'Update' : 'Create')}</button>
            <button type="button" onClick={resetForm} style={{
              padding: '0.6rem 1.2rem',
              background: '#95a5a6',
              color: 'white',
              border: 'none',
              borderRadius: 4,
              cursor: 'pointer',
              fontWeight: 600,
            }}>Cancel</button>
          </div>
        </form>
      )}

      {loading ? (
        <p>Loading providers...</p>
      ) : (
        <div style={{ display: 'grid', gap: '0.8rem' }}>
          {providers.map(p => {
            const h = health.find(h => h.provider === p.provider)
            return (
              <div key={p.id} style={{
                background: 'white',
                padding: '1.2rem',
                borderRadius: 8,
                boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                opacity: p.is_active ? 1 : 0.6,
              }}>
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center', marginBottom: 4 }}>
                    <span style={{ fontWeight: 600, fontSize: '1.05rem', color: '#1a1a2e' }}>{p.provider}</span>
                    <span style={{ fontSize: '0.75rem', color: '#666', textTransform: 'uppercase' }}>{p.default_model}</span>
                    {!p.is_active && <span style={{ fontSize: '0.75rem', color: '#e74c3c', fontWeight: 600 }}>INACTIVE</span>}
                    {h && (
                      <span style={{
                        fontSize: '0.75rem',
                        color: h.ok ? '#2ecc71' : h.configured ? '#e74c3c' : '#999',
                        fontWeight: 600,
                      }}>
                        {h.ok ? '✓ Healthy' : h.configured ? '✗ Unhealthy' : '— Mock'}
                        {h.latency_ms !== null && h.latency_ms !== undefined ? ` (${h.latency_ms}ms)` : ''}
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: '0.8rem', color: '#666' }}>
                    Base URL: {p.base_url || 'default'} · Priority: {p.priority}
                  </div>
                  <pre style={{
                    margin: '0.4rem 0 0',
                    fontSize: '0.8rem',
                    background: '#f8f9fa',
                    padding: '0.5rem',
                    borderRadius: 4,
                    overflow: 'auto',
                    maxHeight: 120,
                  }}>{JSON.stringify(p.config, null, 2)}</pre>
                  {h?.error && <div style={{ fontSize: '0.75rem', color: '#e74c3c', marginTop: 4 }}>Error: {h.error}</div>}
                  <div style={{ fontSize: '0.75rem', color: '#999', marginTop: 6 }}>
                    Updated: {new Date(p.updated_at).toLocaleString()}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', marginLeft: '1rem' }}>
                  <button onClick={() => startEdit(p)} style={{
                    padding: '0.4rem 0.8rem',
                    background: '#3498db',
                    color: 'white',
                    border: 'none',
                    borderRadius: 4,
                    cursor: 'pointer',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                  }}>Edit</button>
                  <button onClick={() => toggleActive(p.id, p.is_active)} style={{
                    padding: '0.4rem 0.8rem',
                    background: p.is_active ? '#f39c12' : '#2ecc71',
                    color: 'white',
                    border: 'none',
                    borderRadius: 4,
                    cursor: 'pointer',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                  }}>{p.is_active ? 'Disable' : 'Enable'}</button>
                </div>
              </div>
            )
          })}
          {providers.length === 0 && <p style={{ color: '#999' }}>No providers configured.</p>}
        </div>
      )}
    </div>
  )
}
