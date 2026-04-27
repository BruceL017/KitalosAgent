import { useEffect, useState } from 'react'
import { api } from '../api'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

interface SkillVersion {
  version: string
  created_at: string
  description?: string
}

interface Skill {
  id: number
  name: string
  description: string | null
  current_version: string
  versions?: SkillVersion[]
  created_at: string
  updated_at: string
}

export default function Skills() {
  const [skills, setSkills] = useState<Skill[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedSkill, setSelectedSkill] = useState<Skill | null>(null)
  const [versions, setVersions] = useState<SkillVersion[]>([])
  const [versionsLoading, setVersionsLoading] = useState(false)
  const [rollingBack, setRollingBack] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    api.get(`${API_URL}/api/skills`)
      .then(res => setSkills(res.data))
      .catch(err => console.error(err))
      .finally(() => setLoading(false))
  }, [])

  const fetchVersions = async (skill: Skill) => {
    setSelectedSkill(skill)
    setVersionsLoading(true)
    try {
      const res = await api.get(`${API_URL}/api/skills/${skill.id}`)
      const detail = res.data
      setVersions(detail.versions || [])
    } catch (err) {
      console.error(err)
      setVersions(skill.versions || [])
    } finally {
      setVersionsLoading(false)
    }
  }

  const handleRollback = async (skillId: number, targetVersion: string) => {
    if (!confirm(`Rollback skill to version ${targetVersion}?`)) return
    setRollingBack(targetVersion)
    try {
      await api.post(`${API_URL}/api/rollback/skill`, { skill_id: skillId, target_version: targetVersion })
      const res = await api.get(`${API_URL}/api/skills`)
      setSkills(res.data)
      if (selectedSkill?.id === skillId) {
        const updated = res.data.find((s: Skill) => s.id === skillId)
        if (updated) setSelectedSkill(updated)
      }
    } catch (err) {
      console.error(err)
      alert('Rollback failed')
    } finally {
      setRollingBack(null)
    }
  }

  return (
    <div>
      <h2>Skills</h2>
      {loading ? (
        <p>Loading skills...</p>
      ) : (
        <div style={{ display: 'grid', gap: '0.8rem' }}>
          {skills.map(skill => (
            <div key={skill.id} style={{
              background: 'white',
              padding: '1.2rem',
              borderRadius: 8,
              boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '1.1rem', color: '#1a1a2e' }}>{skill.name}</div>
                  <div style={{ color: '#666', fontSize: '0.9rem', marginTop: 4 }}>{skill.description || 'No description'}</div>
                  <div style={{ fontSize: '0.8rem', color: '#999', marginTop: 6 }}>
                    Version: {skill.current_version} · Updated: {new Date(skill.updated_at).toLocaleString()}
                  </div>
                </div>
                <button onClick={() => fetchVersions(skill)} style={{
                  padding: '0.5rem 1rem',
                  background: '#e94560',
                  color: 'white',
                  border: 'none',
                  borderRadius: 4,
                  cursor: 'pointer',
                  fontWeight: 600,
                  fontSize: '0.85rem',
                }}>View Versions</button>
              </div>

              {selectedSkill?.id === skill.id && (
                <div style={{ marginTop: '1rem', padding: '1rem', background: '#f8f9fa', borderRadius: 6 }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.6rem', color: '#1a1a2e' }}>Version History</div>
                  {versionsLoading ? (
                    <p style={{ fontSize: '0.85rem', color: '#999' }}>Loading versions...</p>
                  ) : versions.length === 0 ? (
                    <p style={{ fontSize: '0.85rem', color: '#999' }}>No version history available.</p>
                  ) : (
                    <div style={{ display: 'grid', gap: '0.5rem' }}>
                      {versions.map((v, idx) => (
                        <div key={idx} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '0.6rem 0.8rem',
                          background: 'white',
                          borderRadius: 4,
                          border: v.version === skill.current_version ? '1px solid #2ecc71' : '1px solid #eee',
                        }}>
                          <div>
                            <span style={{ fontWeight: 600, fontSize: '0.85rem' }}>{v.version}</span>
                            {v.version === skill.current_version && <span style={{ fontSize: '0.75rem', color: '#2ecc71', marginLeft: 8, fontWeight: 600 }}>CURRENT</span>}
                            <div style={{ fontSize: '0.75rem', color: '#999' }}>{new Date(v.created_at).toLocaleString()}</div>
                          </div>
                          {v.version !== skill.current_version && (
                            <button onClick={() => handleRollback(skill.id, v.version)} disabled={rollingBack === v.version} style={{
                              padding: '0.3rem 0.7rem',
                              background: rollingBack === v.version ? '#ccc' : '#e94560',
                              color: 'white',
                              border: 'none',
                              borderRadius: 4,
                              cursor: rollingBack === v.version ? 'not-allowed' : 'pointer',
                              fontSize: '0.75rem',
                              fontWeight: 600,
                            }}>{rollingBack === v.version ? 'Rolling back...' : 'Rollback'}</button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
          {skills.length === 0 && <p style={{ color: '#999' }}>No skills found.</p>}
        </div>
      )}
    </div>
  )
}
