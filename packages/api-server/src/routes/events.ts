import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';
import { taskWsConnections } from '../main.js';

export default async function eventsRoutes(app: FastifyInstance) {
  // List events for a task
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM task_events WHERE task_id = $1 ORDER BY sequence_number ASC',
      [taskId]
    );
    return result.rows;
  });

  // Create event
  app.post('/', async (request, reply) => {
    const { task_id, event_type, payload, sequence_number, parent_event_id } = request.body as any;
    const result = await pool.query(
      `INSERT INTO task_events (task_id, event_type, payload, sequence_number, parent_event_id)
       VALUES ($1, $2, $3, $4, $5)
       RETURNING *`,
      [task_id, event_type, JSON.stringify(payload), sequence_number, parent_event_id || null]
    );
    const event = result.rows[0];

    // Broadcast to WebSocket connections for this task
    const conns = taskWsConnections.get(String(task_id));
    if (conns) {
      const message = JSON.stringify({
        type: 'task_event',
        event_type: event.event_type,
        payload: event.payload,
        sequence_number: event.sequence_number,
        created_at: event.created_at,
      });
      for (const ws of conns) {
        if (ws.readyState === 1) {
          ws.send(message);
        }
      }
    }

    return reply.status(201).send(event);
  });

  // Replay: get all events for a task in order
  app.get('/replay/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      `SELECT * FROM task_events WHERE task_id = $1 ORDER BY sequence_number ASC`,
      [taskId]
    );
    return {
      task_id: Number(taskId),
      total_events: result.rows.length,
      events: result.rows,
    };
  });
}
