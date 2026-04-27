import { apiFetch } from '../client.js';

export async function listSkills() {
  const skills = await apiFetch('/api/skills');
  console.log(`Skills (${skills.length} total):`);
  for (const s of skills) {
    console.log(`  #${s.id} ${s.name} (v${s.current_version}) — ${s.category} — ${s.is_active ? 'active' : 'inactive'}`);
  }
}

export async function rollbackSkill(skillId: string, targetVersion?: string) {
  if (!targetVersion) {
    const skill = await apiFetch(`/api/skills/${skillId}`);
    console.log(`Skill #${skillId} versions:`);
    for (const v of skill.versions) {
      const active = v.is_active ? '← ACTIVE' : '';
      console.log(`  v${v.version_number} — ${v.created_at} ${active}`);
    }
    return;
  }

  const result = await apiFetch('/api/rollback/skill', {
    method: 'POST',
    body: JSON.stringify({ skill_id: Number(skillId), target_version: Number(targetVersion) }),
  });
  console.log(`Skill rollback: ${JSON.stringify(result)}`);
}
