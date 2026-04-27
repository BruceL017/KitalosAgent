import { apiFetch } from '../client.js';

export async function dryRunRollback(planId: string) {
  const result = await apiFetch(`/api/rollback/${planId}/dry-run`, { method: 'POST' });
  console.log(`Rollback dry-run for plan #${planId}:`);
  console.log(`  Strategy: ${result.strategy}`);
  console.log(`  Steps:`);
  for (const step of result.estimated_steps) {
    console.log(`    - ${step}`);
  }
}

export async function executeRollback(planId: string) {
  const result = await apiFetch(`/api/rollback/${planId}/execute`, { method: 'POST' });
  console.log(`Rollback executed for plan #${planId}:`);
  console.log(`  Status: ${result.status}`);
  console.log(`  Executed at: ${result.executed_at}`);
}
