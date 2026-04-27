import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

const AGENT_RUNTIME_URL = process.env.AGENT_RUNTIME_URL || 'http://localhost:8000';

export default async function approvalsRoutes(app: FastifyInstance) {
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM approvals WHERE task_id = $1 ORDER BY created_at DESC',
      [taskId]
    );
    return result.rows;
  });

  app.get('/pending', async () => {
    const result = await pool.query(
      "SELECT a.*, t.title as task_title FROM approvals a JOIN tasks t ON t.id = a.task_id WHERE a.status = 'pending' ORDER BY a.created_at DESC"
    );
    return result.rows;
  });

  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query('SELECT * FROM approvals WHERE id = $1', [id]);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Approval not found' });
    }
    return result.rows[0];
  });

  app.post('/:id/approve', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { approved_by, reason } = request.body as any;

    const client = await pool.connect();
    try {
      await client.query('BEGIN');

      const approvalResult = await client.query(
        "UPDATE approvals SET status = 'approved', approved_by = $1, reason = $2, decided_at = NOW() WHERE id = $3 RETURNING *",
        [approved_by || 1, reason || '', id]
      );
      if (approvalResult.rows.length === 0) {
        await client.query('ROLLBACK');
        return reply.status(404).send({ error: 'Approval not found' });
      }
      const approval = approvalResult.rows[0];

      // If task is waiting_approval, transition back to executing and notify agent runtime
      const taskResult = await client.query(
        "SELECT * FROM tasks WHERE id = $1",
        [approval.task_id]
      );
      if (taskResult.rows.length > 0) {
        const task = taskResult.rows[0];
        if (task.status === 'waiting_approval') {
          await client.query(
            "UPDATE tasks SET status = 'executing', current_state = 'executing', updated_at = NOW() WHERE id = $1",
            [approval.task_id]
          );
        }
      }

      await client.query('COMMIT');

      // Notify agent runtime to resume
      try {
        await fetch(`${AGENT_RUNTIME_URL}/api/tasks/${approval.task_id}/resume`, { method: 'POST' });
      } catch (e) {
        // Agent runtime may not be reachable; task will be picked up on next poll
      }

      return approval;
    } catch (err) {
      await client.query('ROLLBACK');
      throw err;
    } finally {
      client.release();
    }
  });

  app.post('/:id/reject', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { approved_by, reason } = request.body as any;

    const client = await pool.connect();
    try {
      await client.query('BEGIN');

      const approvalResult = await client.query(
        "UPDATE approvals SET status = 'rejected', approved_by = $1, reason = $2, decided_at = NOW() WHERE id = $3 RETURNING *",
        [approved_by || 1, reason || '', id]
      );
      if (approvalResult.rows.length === 0) {
        await client.query('ROLLBACK');
        return reply.status(404).send({ error: 'Approval not found' });
      }
      const approval = approvalResult.rows[0];

      // Transition task to failed when approval is rejected
      await client.query(
        "UPDATE tasks SET status = 'failed', current_state = 'failed', updated_at = NOW() WHERE id = $1",
        [approval.task_id]
      );

      await client.query('COMMIT');
      return approval;
    } catch (err) {
      await client.query('ROLLBACK');
      throw err;
    } finally {
      client.release();
    }
  });
}
