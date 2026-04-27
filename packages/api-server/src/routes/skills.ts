import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function skillsRoutes(app: FastifyInstance) {
  // List skills
  app.get('/', async () => {
    const result = await pool.query(
      `SELECT s.*, sv.version_number as active_version, sv.content as active_version_content
       FROM skills s
       LEFT JOIN skill_versions sv ON sv.skill_id = s.id AND sv.is_active = TRUE
       ORDER BY s.updated_at DESC`
    );
    return result.rows;
  });

  // Get skill with versions
  app.get('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const skillResult = await pool.query('SELECT * FROM skills WHERE id = $1', [id]);
    if (skillResult.rows.length === 0) {
      return reply.status(404).send({ error: 'Skill not found' });
    }

    const versionsResult = await pool.query(
      'SELECT * FROM skill_versions WHERE skill_id = $1 ORDER BY version_number DESC',
      [id]
    );

    return {
      ...skillResult.rows[0],
      versions: versionsResult.rows,
    };
  });

  // Get active version content
  app.get('/:id/active-version', async (request, reply) => {
    const { id } = request.params as { id: string };
    const result = await pool.query(
      'SELECT * FROM skill_versions WHERE skill_id = $1 AND is_active = TRUE LIMIT 1',
      [id]
    );
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'Active version not found' });
    }
    return result.rows[0];
  });
}
