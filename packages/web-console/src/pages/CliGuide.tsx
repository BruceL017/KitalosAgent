export default function CliGuide() {
  const commands = [
    { cmd: 'agent chat', desc: 'Start interactive chat session' },
    { cmd: 'agent chat --session <id>', desc: 'Resume existing session' },
    { cmd: 'agent task create "<title>"', desc: 'Create a new task' },
    { cmd: 'agent task run <task_id>', desc: 'Execute a task' },
    { cmd: 'agent task status <task_id>', desc: 'Check task status' },
    { cmd: 'agent task events <task_id>', desc: 'List task events' },
    { cmd: 'agent task replay <task_id>', desc: 'Replay task timeline' },
    { cmd: 'agent task retry <task_id>', desc: 'Retry a failed task' },
    { cmd: 'agent task cancel <task_id>', desc: 'Cancel a task' },
    { cmd: 'agent memory search "<query>"', desc: 'Search memories' },
    { cmd: 'agent memory list', desc: 'List all memories' },
    { cmd: 'agent skill list', desc: 'List all skills' },
    { cmd: 'agent skill rollback <skill_id> [version]', desc: 'Rollback skill version' },
    { cmd: 'agent approvals list', desc: 'List pending approvals' },
    { cmd: 'agent rollback dry-run <plan_id>', desc: 'Dry-run rollback plan' },
    { cmd: 'agent rollback execute <plan_id>', desc: 'Execute rollback plan' },
  ]

  return (
    <div>
      <h2>CLI Reference</h2>
      <p style={{ color: '#666', marginBottom: '1.5rem' }}>
        Install the CLI from <code>apps/cli</code> and use it to interact with the Agent from your terminal.
      </p>
      <div style={{ display: 'grid', gap: '0.6rem' }}>
        {commands.map((c, i) => (
          <div key={i} style={{
            background: 'white', padding: '0.8rem 1rem', borderRadius: 6, boxShadow: '0 1px 4px rgba(0,0,0,0.04)', display: 'flex', alignItems: 'center', gap: '1rem'
          }}>
            <code style={{
              background: '#1a1a2e', color: '#e94560', padding: '0.3rem 0.6rem', borderRadius: 4, fontSize: '0.85rem', whiteSpace: 'nowrap'
            }}>{c.cmd}</code>
            <span style={{ color: '#444', fontSize: '0.9rem' }}>{c.desc}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
