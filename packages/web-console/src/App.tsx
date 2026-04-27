import { Routes, Route, Link, useLocation } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import TaskCreate from './pages/TaskCreate'
import TaskDetail from './pages/TaskDetail'
import Memories from './pages/Memories'
import Skills from './pages/Skills'
import Approvals from './pages/Approvals'
import Providers from './pages/Providers'
import McpServers from './pages/McpServers'
import Replay from './pages/Replay'
import Sessions from './pages/Sessions'
import CliGuide from './pages/CliGuide'
import Audit from './pages/Audit'
import Evals from './pages/Evals'

const navItems = [
  { to: '/', label: 'Dashboard' },
  { to: '/tasks/new', label: 'New Task' },
  { to: '/memories', label: 'Memories' },
  { to: '/skills', label: 'Skills' },
  { to: '/approvals', label: 'Approvals' },
  { to: '/providers', label: 'Providers' },
  { to: '/mcp', label: 'MCP' },
  { to: '/sessions', label: 'Sessions' },
  { to: '/audit', label: 'Audit' },
  { to: '/evals', label: 'Evals' },
  { to: '/replay', label: 'Replay' },
  { to: '/cli', label: 'CLI' },
]

function App() {
  const location = useLocation()
  const { user, isAuthenticated, logout, loading } = useAuth()

  if (loading) {
    return (
      <div style={{
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        height: '100vh',
        color: '#666',
      }}>
        Loading...
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Login />
  }

  return (
    <div>
      <nav style={{
        background: '#1a1a2e',
        padding: '1rem 2rem',
        color: 'white',
        display: 'flex',
        gap: '1.5rem',
        alignItems: 'center',
        flexWrap: 'wrap',
      }}>
        <h1 style={{ margin: 0, fontSize: '1.2rem' }}>🤖 Enterprise Agent</h1>
        {navItems.map(item => {
          const active = location.pathname === item.to || (item.to !== '/' && location.pathname.startsWith(item.to))
          return (
            <Link
              key={item.to}
              to={item.to}
              style={{
                color: active ? '#e94560' : '#a0a0b0',
                textDecoration: 'none',
                fontWeight: active ? 600 : 500,
                fontSize: '0.9rem',
              }}
            >
              {item.label}
            </Link>
          )
        })}
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <span style={{ fontSize: '0.85rem', color: '#a0a0b0' }}>
            {user?.name || user?.email || 'User'}
          </span>
          <button
            onClick={logout}
            style={{
              padding: '0.4rem 0.8rem',
              background: 'transparent',
              color: '#e94560',
              border: '1px solid #e94560',
              borderRadius: 4,
              cursor: 'pointer',
              fontSize: '0.8rem',
              fontWeight: 600,
            }}
          >
            Logout
          </button>
        </div>
      </nav>

      <main style={{ padding: '2rem', maxWidth: 1200, margin: '0 auto' }}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/tasks/new" element={<TaskCreate />} />
          <Route path="/tasks/:id" element={<TaskDetail />} />
          <Route path="/memories" element={<Memories />} />
          <Route path="/skills" element={<Skills />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/providers" element={<Providers />} />
          <Route path="/mcp" element={<McpServers />} />
          <Route path="/sessions" element={<Sessions />} />
          <Route path="/sessions/:id" element={<Sessions />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/evals" element={<Evals />} />
          <Route path="/replay" element={<Replay />} />
          <Route path="/cli" element={<CliGuide />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
