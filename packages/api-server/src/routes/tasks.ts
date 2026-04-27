import { FastifyInstance } from 'fastify';
import { pool, redis } from '../db/index.js';
import { z } from 'zod';

const CreateTaskSchema = z.object({
  title: z.string().min(1).max(500),
  description: z.string().optional(),
  priority: z.enum(['low', 'medium', 'high', 'critical']).default('medium'),
  goal: z.record(z.any()).default({}),
  context: z.record(z.any()).default({}),
  created_by: z.number().optional(),
  permission_mode: z.enum(['read_only', 'workspace_write', 'approval_required', 'admin_full_access']).default('workspace_write'),
});

export default async function tasksRoutes(app: FastifyInstance) {
  // List tasks
  app.get('/', async (request, reply) => {
    const { status, limit = '20', offset = '0' } = request.query as Record<string, string>;
    let sql = 'SELECT * FROM tasks';
    const params: any[] = [];
    const conditions: string[] = [];

    if (status) {
      conditions.push(`status = $${params.length + 1}`);
      params.push(status);
    }

    if (conditions.length > 0) {
      sql += ' WHERE ' + conditions.join(' AND ');
    }

    sql += ` ORDER BY created_at DESC LIMIT $${params.length + 1} OFFSET $${params.length + 2}`;
    params.push(Number(limit), Number(offset));

    const result = await pool.query(sql, params);
    return result.rows;
  });

  // Get single task
  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query('SELECT * FROM tasks WHERE id = $1', [id]);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Task not found' });
    }
    return result.rows[0];
  });

  // Create task
  app.post('/', async (request, reply) => {
    const body = CreateTaskSchema.parse(request.body);
    const result = await pool.query(
      `INSERT INTO tasks (title, description, priority, goal, context, created_by, status, permission_mode)
       VALUES ($1, $2, $3, $4, $5, $6, 'pending', $7)
       RETURNING *`,
      [body.title, body.description, body.priority, JSON.stringify(body.goal), JSON.stringify(body.context), body.created_by || 1, body.permission_mode]
    );
    const task = result.rows[0];

    // Publish to Redis for agent runtime
    await redis.publish('task:created', JSON.stringify(task));

    return reply.status(201).send(task);
  });

  // Update task status
  app.patch('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { status, current_state, result: taskResult, metadata, retry_count } = request.body as any;

    const updates: string[] = [];
    const values: any[] = [];

    if (status) {
      updates.push(`status = $${values.length + 1}`);
      values.push(status);
      if (status === 'running') {
        updates.push(`started_at = NOW()`);
      }
      if (status === 'completed' || status === 'failed') {
        updates.push(`completed_at = NOW()`);
      }
    }
    if (current_state) {
      updates.push(`current_state = $${values.length + 1}`);
      values.push(current_state);
    }
    if (taskResult !== undefined) {
      updates.push(`result = $${values.length + 1}`);
      values.push(JSON.stringify(taskResult));
    }
    if (metadata !== undefined) {
      updates.push(`metadata = $${values.length + 1}`);
      values.push(JSON.stringify(metadata));
    }
    if (retry_count !== undefined) {
      updates.push(`retry_count = $${values.length + 1}`);
      values.push(retry_count);
    }

    if (updates.length === 0) {
      return reply.status(400).send({ error: 'No fields to update' });
    }

    updates.push(`updated_at = NOW()`);
    values.push(id);

    const sql = `UPDATE tasks SET ${updates.join(', ')} WHERE id = $${values.length} RETURNING *`;
    const result = await pool.query(sql, values);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Task not found' });
    }

    return result.rows[0];
  });

  // WebSocket: real-time task updates
  app.get('/ws/updates', { websocket: true }, (socket) => {
    const subscriber = redis.duplicate();
    subscriber.subscribe('task:events');

    subscriber.on('message', (channel: string, message: string) => {
      socket.socket.send(message);
    });

    socket.socket.on('close', () => {
      subscriber.unsubscribe();
      subscriber.disconnect();
    });
  });
}
