import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface MCPServer {
  id: number
  name: string
  server_type: string
  endpoint: string | null
  command: string | null
  capabilities: any
  is_active: boolean
  created_at: string
}

export default function McpServers() {
  const [servers, setServers] = useState<MCPServer[]>([])
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState({ name: '', server_type: 'sse', endpoint: '', command: '', capabilities: '{}' })

  async function fetchServers() {
    try {
      const res = await api.get(`${API_URL}/api/mcp/servers`)
      setServers(res.data)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchServers()
  }, [])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    try {
      await api.post(`${API_URL}/api/mcp/servers`, {
        name: form.name,
        server_type: form.server_type,
        endpoint: form.endpoint,
        command: form.command,
        args: [],
        env: {},
        capabilities: JSON.parse(form.capabilities || '{}'),
      })
      setForm({ name: '', server_type: 'sse', endpoint: '', command: '', capabilities: '{}' })
      fetchServers()
    } catch (err) {
      alert('Failed to add server')
    }
  }

  async function handleDelete(id: number) {
    if (!confirm('Delete this MCP server?')) return
    try {
      await api.delete(`${API_URL}/api/mcp/servers/${id}`)
      fetchServers()
    } catch (err) {
      alert('Failed to delete')
    }
  }

  return (
    <div>
      <h2>MCP Servers</h2>
      <form onSubmit={handleSubmit} style={{ background: 'white', padding: '1.5rem', borderRadius: 8, marginBottom: '1.5rem', boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
        <div style={{ display: 'grid', gap: '0.8rem', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>
          <input placeholder="Name" value={form.name} onChange={e => setForm({...form, name: e.target.value})} required style={{ padding: '0.5rem' }} />
          <select value={form.server_type} onChange={e => setForm({...form, server_type: e.target.value})} style={{ padding: '0.5rem' }}>
            <option value="sse">SSE</option>
            <option value="stdio">STDIO</option>
            <option value="http">HTTP</option>
          </select>
          <input placeholder="Endpoint URL" value={form.endpoint} onChange={e => setForm({...form, endpoint: e.target.value})} style={{ padding: '0.5rem' }} />
          <input placeholder="Command (optional)" value={form.command} onChange={e => setForm({...form, command: e.target.value})} style={{ padding: '0.5rem' }} />
          <input placeholder='Capabilities JSON' value={form.capabilities} onChange={e => setForm({...form, capabilities: e.target.value})} style={{ padding: '0.5rem' }} />
        </div>
        <button type="submit" style={{ marginTop: '1rem', padding: '0.6rem 1.2rem', background: '#e94560', color: 'white', border: 'none', borderRadius: 4, fontWeight: 600 }}>Add Server</button>
      </form>

      {loading ? <p>Loading...</p> : (
        <div style={{ display: 'grid', gap: '1rem' }}>
          {servers.map(s => (
            <div key={s.id} style={{ background: 'white', padding: '1rem', borderRadius: 8, boxShadow: '0 1px 4px rgba(0,0,0,0.04)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <strong>{s.name}</strong> <span style={{ fontSize: '0.8rem', color: '#666' }}>({s.server_type})</span>
                <div style={{ fontSize: '0.85rem', color: '#666' }}>{s.endpoint || s.command || 'No endpoint'}</div>
              </div>
              <button onClick={() => handleDelete(s.id)} style={{ padding: '0.4rem 0.8rem', background: '#e74c3c', color: 'white', border: 'none', borderRadius: 4 }}>Delete</button>
            </div>
          ))}
          {servers.length === 0 && <p style={{ color: '#999' }}>No MCP servers configured.</p>}
        </div>
      )}
    </div>
  )
}
