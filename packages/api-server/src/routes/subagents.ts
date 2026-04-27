import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function subagentsRoutes(app: FastifyInstance) {
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM subagents WHERE task_id = $1 ORDER BY created_at DESC',
      [taskId]
    );
    return result.rows;
  });
}
