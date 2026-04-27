import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

const AGENT_RUNTIME_URL = process.env.AGENT_RUNTIME_URL || 'http://localhost:8001';

export default async function rollbackRoutes(app: FastifyInstance) {
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM rollback_plans WHERE task_id = $1 ORDER BY created_at DESC',
      [taskId]
    );
    return result.rows;
  });

  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query('SELECT * FROM rollback_plans WHERE id = $1', [id]);
    if (result.rows.length === 0) return reply.status(404).send({ error: 'Plan not found' });
    return result.rows[0];
  });

  app.post('/:id/dry-run', async (request, reply) => {
    const { id } = request.params as { id: string };
    // Prefer Agent Runtime dry-run if available
    try {
      const runtimeRes = await fetch(`${AGENT_RUNTIME_URL}/api/rollback/${id}/dry-run`, { method: 'POST' });
      if (runtimeRes.ok) {
        return await runtimeRes.json();
      }
    } catch (e) {
      // fallback to local
    }
    const result = await pool.query('SELECT * FROM rollback_plans WHERE id = $1', [id]);
    if (result.rows.length === 0) return reply.status(404).send({ error: 'Plan not found' });
    const plan = result.rows[0];
    return {
      rollback_plan_id: plan.id,
      task_id: plan.task_id,
      strategy: plan.strategy,
      plan_payload: plan.plan_payload,
      dry_run: true,
      estimated_steps: [
        `Strategy: ${plan.strategy}`,
        `Review payload: ${JSON.stringify(plan.plan_payload).slice(0, 500)}`,
        'No actual changes will be made in dry-run mode'
      ],
    };
  });

  app.post('/:id/execute', async (request, reply) => {
    const { id } = request.params as { id: string };

    // Step 1: Call Agent Runtime RollbackEngine to actually execute compensation logic
    let executionResult: any = {};
    try {
      const runtimeRes = await fetch(`${AGENT_RUNTIME_URL}/api/rollback/${id}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });
      if (runtimeRes.ok) {
        executionResult = await runtimeRes.json();
      } else {
        executionResult = { error: `Agent Runtime returned ${runtimeRes.status}` };
      }
    } catch (e: any) {
      executionResult = { error: `Agent Runtime unreachable: ${e.message}` };
    }

    // Step 2: Update local plan status and record event
    const result = await pool.query(
      "UPDATE rollback_plans SET status = 'executed', execution_result = $2, executed_at = NOW() WHERE id = $1 RETURNING *",
      [id, JSON.stringify(executionResult)]
    );
    if (result.rows.length === 0) return reply.status(404).send({ error: 'Plan not found' });

    const plan = result.rows[0];
    await pool.query(
      `INSERT INTO task_events (task_id, event_type, payload, sequence_number, created_at)
       VALUES ($1, 'rollback.executed', $2, (
         SELECT COALESCE(MAX(sequence_number), 0) + 1 FROM task_events WHERE task_id = $1
       ), NOW())`,
      [plan.task_id, JSON.stringify({ rollback_plan_id: plan.id, strategy: plan.strategy, execution_result: executionResult })]
    );

    return { ...plan, execution_result: executionResult };
  });

  app.post('/skill', async (request, reply) => {
    const { skill_id, target_version } = request.body as any;
    // Update skill_versions to activate target version
    const client = await pool.connect();
    try {
      await client.query('BEGIN');
      await client.query(
        'UPDATE skill_versions SET is_active = FALSE WHERE skill_id = $1',
        [skill_id]
      );
      await client.query(
        'UPDATE skill_versions SET is_active = TRUE WHERE skill_id = $1 AND version_number = $2',
        [skill_id, target_version]
      );
      await client.query(
        'UPDATE skills SET current_version = $1, updated_at = NOW() WHERE id = $2',
        [target_version, skill_id]
      );
      await client.query('COMMIT');
      return { skill_id, target_version, status: 'rolled_back' };
    } catch (err) {
      await client.query('ROLLBACK');
      throw err;
    } finally {
      client.release();
    }
  });
}
