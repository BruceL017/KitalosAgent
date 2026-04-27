import { apiFetch } from '../client.js';

export async function searchMemories(query: string) {
  const memories = await apiFetch(`/api/memories?query=${encodeURIComponent(query)}`);
  console.log(`Memories matching "${query}" (${memories.length} results):`);
  for (const m of memories) {
    console.log(`  [#${m.id}] ${m.memory_type} | scope=${m.scope} | confidence=${m.confidence}`);
    console.log(`    ${m.content.slice(0, 200)}`);
  }
}

export async function listMemories() {
  const memories = await apiFetch('/api/memories?limit=50');
  console.log(`Memories (${memories.length} results):`);
  for (const m of memories) {
    const active = m.is_active ? '✓' : '✗';
    console.log(`  [${active}] #${m.id} ${m.memory_type} | scope=${m.scope} | ${m.content.slice(0, 80)}`);
  }
}
