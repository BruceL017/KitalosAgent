import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function evalsRoutes(app: FastifyInstance) {
  app.get('/', async (request, reply) => {
    const { task_id, limit = '50', offset = '0' } = request.query as any;
    let sql = `SELECT e.*, t.title as task_title, t.status as task_status
               FROM eval_runs e
               LEFT JOIN tasks t ON t.id = e.task_id
               WHERE 1=1`;
    const params: any[] = [];
    let pIdx = 1;

    if (task_id) {
      sql += ` AND e.task_id = $${pIdx++}`;
      params.push(task_id);
    }

    sql += ` ORDER BY e.created_at DESC LIMIT $${pIdx++} OFFSET $${pIdx++}`;
    params.push(Number(limit), Number(offset));

    const result = await pool.query(sql, params);
    return result.rows;
  });

  app.get('/summary', async () => {
    const total = await pool.query('SELECT COUNT(*) as count FROM eval_runs');
    const avgScore = await pool.query('SELECT AVG(score) as avg FROM eval_runs');
    const byType = await pool.query(`
      SELECT eval_type, COUNT(*) as count, AVG(score) as avg_score
      FROM eval_runs
      GROUP BY eval_type
    `);
    return {
      total_evals: Number(total.rows[0].count),
      average_score: Number(avgScore.rows[0].avg) || 0,
      by_type: byType.rows,
    };
  });

  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      'SELECT * FROM eval_runs WHERE task_id = $1 ORDER BY created_at DESC',
      [taskId]
    );
    return result.rows;
  });
}
