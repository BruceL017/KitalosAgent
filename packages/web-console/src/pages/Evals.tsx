import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface EvalRun {
  id: number
  task_id: number
  task_title?: string
  eval_type: string
  score: number
  metrics: any
  created_at: string
}

interface EvalSummary {
  total_evals: number
  average_score: number
  by_type: { eval_type: string; count: string; avg_score: string }[]
}

export default function Evals() {
  const [evals, setEvals] = useState<EvalRun[]>([])
  const [summary, setSummary] = useState<EvalSummary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      api.get(`${API_URL}/api/evals?limit=50`),
      api.get(`${API_URL}/api/evals/summary`).catch(() => ({ data: null })),
    ])
      .then(([evalsRes, summaryRes]) => {
        setEvals(evalsRes.data)
        setSummary(summaryRes.data)
      })
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }, [])

  const scoreColor = (score: number) => {
    if (score >= 80) return '#2ecc71'
    if (score >= 50) return '#f39c12'
    return '#e74c3c'
  }

  return (
    <div>
      <h2>Eval & Benchmark</h2>

      {summary && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
          gap: '1rem',
          marginBottom: '1.5rem',
        }}>
          <div style={{ background: 'white', padding: '1rem', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
            <div style={{ fontSize: '0.8rem', color: '#666' }}>Total Evals</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: '#1a1a2e' }}>{summary.total_evals}</div>
          </div>
          <div style={{ background: 'white', padding: '1rem', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
            <div style={{ fontSize: '0.8rem', color: '#666' }}>Average Score</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: scoreColor(summary.average_score) }}>
              {summary.average_score.toFixed(1)}
            </div>
          </div>
          {summary.by_type.map(bt => (
            <div key={bt.eval_type} style={{ background: 'white', padding: '1rem', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
              <div style={{ fontSize: '0.8rem', color: '#666' }}>{bt.eval_type}</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700, color: '#1a1a2e' }}>
                {Number(bt.avg_score).toFixed(1)}
              </div>
              <div style={{ fontSize: '0.75rem', color: '#999' }}>{bt.count} runs</div>
            </div>
          ))}
        </div>
      )}

      {loading ? <p>Loading...</p> : (
        <div style={{ display: 'grid', gap: '0.6rem' }}>
          {evals.map(ev => (
            <div key={ev.id} style={{
              background: 'white',
              padding: '0.8rem 1rem',
              borderRadius: 6,
              boxShadow: '0 1px 4px rgba(0,0,0,0.04)',
              borderLeft: `4px solid ${scoreColor(ev.score)}`,
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 600 }}>Task #{ev.task_id} {ev.task_title ? `— ${ev.task_title}` : ''}</span>
                <span style={{
                  fontWeight: 700,
                  color: scoreColor(ev.score),
                  fontSize: '1.1rem',
                }}>{ev.score.toFixed(1)}</span>
              </div>
              <div style={{ fontSize: '0.8rem', color: '#666' }}>
                Type: {ev.eval_type} · {new Date(ev.created_at).toLocaleString()}
              </div>
              {ev.metrics && (
                <pre style={{
                  margin: '0.4rem 0 0',
                  fontSize: '0.75rem',
                  background: '#f8f9fa',
                  padding: '0.4rem',
                  borderRadius: 4,
                  overflow: 'auto',
                  maxHeight: 100,
                }}>
                  {JSON.stringify(ev.metrics, null, 2)}
                </pre>
              )}
            </div>
          ))}
          {evals.length === 0 && <p style={{ color: '#999' }}>No eval runs yet.</p>}
        </div>
      )}
    </div>
  )
}
