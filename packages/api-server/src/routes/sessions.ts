import { FastifyInstance } from 'fastify';
import { pool, redis } from '../db/index.js';
import { z } from 'zod';

const CreateSessionSchema = z.object({
  title: z.string().optional(),
  context: z.record(z.any()).default({}),
  created_by: z.number().optional(),
});

const CreateMessageSchema = z.object({
  role: z.enum(['system', 'user', 'assistant', 'tool']),
  content: z.string(),
  tool_calls: z.array(z.any()).optional(),
  metadata: z.record(z.any()).default({}),
});

const CreateTaskInSessionSchema = z.object({
  title: z.string().min(1).max(500),
  description: z.string().optional(),
  priority: z.enum(['low', 'medium', 'high', 'critical']).default('medium'),
  goal: z.record(z.any()).default({}),
  context: z.record(z.any()).default({}),
  created_by: z.number().optional(),
  permission_mode: z.enum(['read_only', 'workspace_write', 'approval_required', 'admin_full_access']).default('workspace_write'),
});

export default async function sessionsRoutes(app: FastifyInstance) {
  // List sessions
  app.get('/', async (request, reply) => {
    const { status, limit = '20', offset = '0' } = request.query as Record<string, string>;
    let sql = 'SELECT * FROM sessions';
    const params: any[] = [];
    const conditions: string[] = [];

    if (status) {
      conditions.push(`status = $${params.length + 1}`);
      params.push(status);
    }

    if (conditions.length > 0) {
      sql += ' WHERE ' + conditions.join(' AND ');
    }
    sql += ` ORDER BY updated_at DESC LIMIT $${params.length + 1} OFFSET $${params.length + 2}`;
    params.push(Number(limit), Number(offset));

    const result = await pool.query(sql, params);
    return result.rows;
  });

  // Create session
  app.post('/', async (request, reply) => {
    const body = CreateSessionSchema.parse(request.body);
    const result = await pool.query(
      `INSERT INTO sessions (title, context, created_by, status)
       VALUES ($1, $2, $3, 'active')
       RETURNING *`,
      [body.title || 'New Session', JSON.stringify(body.context), body.created_by || 1]
    );
    return reply.status(201).send(result.rows[0]);
  });

  // Get session with messages and tasks
  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const sessionResult = await pool.query('SELECT * FROM sessions WHERE id = $1', [id]);
    if (sessionResult.rows.length === 0) {
      return reply.status(404).send({ error: 'Session not found' });
    }

    const messagesResult = await pool.query(
      'SELECT * FROM session_messages WHERE session_id = $1 ORDER BY created_at ASC',
      [id]
    );

    const tasksResult = await pool.query(
      `SELECT t.* FROM tasks t
       JOIN session_task_links stl ON stl.task_id = t.id
       WHERE stl.session_id = $1
       ORDER BY t.created_at DESC`,
      [id]
    );

    return {
      ...sessionResult.rows[0],
      messages: messagesResult.rows,
      tasks: tasksResult.rows,
    };
  });

  // Update session
  app.patch('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { title, status, context, metadata } = request.body as any;
    const updates: string[] = [];
    const values: any[] = [];

    if (title !== undefined) { updates.push(`title = $${values.length + 1}`); values.push(title); }
    if (status !== undefined) { updates.push(`status = $${values.length + 1}`); values.push(status); }
    if (context !== undefined) { updates.push(`context = $${values.length + 1}`); values.push(JSON.stringify(context)); }
    if (metadata !== undefined) { updates.push(`metadata = $${values.length + 1}`); values.push(JSON.stringify(metadata)); }

    if (updates.length === 0) {
      return reply.status(400).send({ error: 'No fields to update' });
    }
    updates.push(`updated_at = NOW()`);
    values.push(id);

    const sql = `UPDATE sessions SET ${updates.join(', ')} WHERE id = $${values.length} RETURNING *`;
    const result = await pool.query(sql, values);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Session not found' });
    }
    return result.rows[0];
  });

  // Add message to session
  app.post('/:id/messages', async (request, reply) => {
    const { id } = request.params as { id: string };
    const body = CreateMessageSchema.parse(request.body);
    const result = await pool.query(
      `INSERT INTO session_messages (session_id, role, content, tool_calls, metadata)
       VALUES ($1, $2, $3, $4, $5)
       RETURNING *`,
      [id, body.role, body.content, JSON.stringify(body.tool_calls || []), JSON.stringify(body.metadata)]
    );

    // Update session updated_at
    await pool.query('UPDATE sessions SET updated_at = NOW() WHERE id = $1', [id]);

    return reply.status(201).send(result.rows[0]);
  });

  // Create task linked to session
  app.post('/:id/tasks', async (request, reply) => {
    const { id } = request.params as { id: string };
    const body = CreateTaskInSessionSchema.parse(request.body);

    const client = await pool.connect();
    try {
      await client.query('BEGIN');

      const taskResult = await client.query(
        `INSERT INTO tasks (title, description, priority, goal, context, created_by, status, permission_mode)
         VALUES ($1, $2, $3, $4, $5, $6, 'pending', $7)
         RETURNING *`,
        [body.title, body.description, body.priority, JSON.stringify(body.goal), JSON.stringify(body.context), body.created_by || 1, body.permission_mode]
      );
      const task = taskResult.rows[0];

      await client.query(
        `INSERT INTO session_task_links (session_id, task_id) VALUES ($1, $2)`,
        [id, task.id]
      );

      await client.query('COMMIT');

      // Publish to Redis for agent runtime
      await redis.publish('task:created', JSON.stringify({ ...task, session_id: id }));

      return reply.status(201).send({ ...task, session_id: id });
    } catch (err) {
      await client.query('ROLLBACK');
      throw err;
    } finally {
      client.release();
    }
  });
}
