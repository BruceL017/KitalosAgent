import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

export default async function mcpRoutes(app: FastifyInstance) {
  app.get('/servers', async () => {
    const result = await pool.query('SELECT * FROM mcp_servers WHERE is_active = TRUE ORDER BY created_at DESC');
    return result.rows;
  });

  app.post('/servers', async (request, reply) => {
    const { name, server_type, endpoint, command, args, env, capabilities } = request.body as any;
    const result = await pool.query(
      `INSERT INTO mcp_servers (name, server_type, endpoint, command, args, env, capabilities)
       VALUES ($1, $2, $3, $4, $5, $6, $7)
       ON CONFLICT (name) DO UPDATE SET
         server_type = EXCLUDED.server_type,
         endpoint = EXCLUDED.endpoint,
         command = EXCLUDED.command,
         args = EXCLUDED.args,
         env = EXCLUDED.env,
         capabilities = EXCLUDED.capabilities,
         updated_at = NOW()
       RETURNING *`,
      [name, server_type, endpoint, command, JSON.stringify(args || []), JSON.stringify(env || {}), JSON.stringify(capabilities || {})]
    );
    return reply.status(201).send(result.rows[0]);
  });

  app.delete('/servers/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    await pool.query('DELETE FROM mcp_servers WHERE id = $1', [id]);
    return { success: true };
  });
}
