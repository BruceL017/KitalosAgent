import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function memoriesRoutes(app: FastifyInstance) {
  app.get('/', async (request, reply) => {
    const { type, scope, query, limit = '20', offset = '0' } = request.query as Record<string, string>;
    let sql = 'SELECT id, memory_type, content, scope, confidence, metadata, source_task_id, is_active, last_used_at, created_at FROM memories';
    const params: any[] = [];
    const conditions: string[] = [];

    if (type) {
      conditions.push(`memory_type = $${params.length + 1}`);
      params.push(type);
    }
    if (scope) {
      conditions.push(`scope = $${params.length + 1}`);
      params.push(scope);
    }
    if (query) {
      conditions.push(`content ILIKE $${params.length + 1}`);
      params.push(`%${query}%`);
    }

    if (conditions.length > 0) {
      sql += ' WHERE ' + conditions.join(' AND ');
    }
    sql += ` ORDER BY created_at DESC LIMIT $${params.length + 1} OFFSET $${params.length + 2}`;
    params.push(Number(limit), Number(offset));

    const result = await pool.query(sql, params);
    return result.rows;
  });

  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query('SELECT * FROM memories WHERE id = $1', [id]);
    if (result.rows.length === 0) return reply.status(404).send({ error: 'Not found' });
    return result.rows[0];
  });

  app.patch('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { is_active } = request.body as any;
    const result = await pool.query(
      'UPDATE memories SET is_active = $1, updated_at = NOW() WHERE id = $2 RETURNING *',
      [is_active, id]
    );
    return result.rows[0];
  });

  app.delete('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    await pool.query('DELETE FROM memories WHERE id = $1', [id]);
    return { success: true };
  });
}
