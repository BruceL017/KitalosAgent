import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function toolCallsRoutes(app: FastifyInstance) {
  // List tool calls for a task
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM tool_calls WHERE task_id = $1 ORDER BY created_at ASC',
      [taskId]
    );
    return result.rows;
  });

  // Get single tool call
  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query('SELECT * FROM tool_calls WHERE id = $1', [id]);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Tool call not found' });
    }
    return result.rows[0];
  });
}
