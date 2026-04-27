import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

const AGENT_RUNTIME_URL = process.env.AGENT_RUNTIME_URL || 'http://localhost:8001';

export default async function providersRoutes(app: FastifyInstance) {
  app.get('/', async () => {
    const result = await pool.query('SELECT id, provider, base_url, default_model, priority, is_active, config, created_at FROM provider_configs ORDER BY priority DESC');
    return result.rows;
  });

  app.get('/status', async () => {
    // Fetch runtime provider health
    try {
      const res = await fetch(`${AGENT_RUNTIME_URL}/health`);
      const data = await res.json() as any;
      return { providers: data.provider_health || [], note: 'From agent-runtime /health' };
    } catch (e) {
      return { providers: [], note: 'Agent runtime unreachable', error: (e as Error).message };
    }
  });

  app.post('/', async (request, reply) => {
    const { provider, api_key_encrypted, base_url, default_model, priority, config } = request.body as any;
    // Note: actual encryption should be done by caller or via a dedicated endpoint.
    // Here we store as-is; Agent Runtime's secret_manager decrypts on load.
    const result = await pool.query(
      `INSERT INTO provider_configs (provider, api_key_encrypted, base_url, default_model, priority, config)
       VALUES ($1, $2, $3, $4, $5, $6)
       ON CONFLICT (provider) DO UPDATE SET
         api_key_encrypted = EXCLUDED.api_key_encrypted,
         base_url = EXCLUDED.base_url,
         default_model = EXCLUDED.default_model,
         priority = EXCLUDED.priority,
         config = EXCLUDED.config,
         updated_at = NOW()
       RETURNING *`,
      [provider, api_key_encrypted, base_url, default_model, priority || 0, JSON.stringify(config || {})]
    );
    const row = result.rows[0];
    delete row.api_key_encrypted;
    return reply.status(201).send(row);
  });

  app.patch('/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const { is_active, priority } = request.body as any;
    const result = await pool.query(
      'UPDATE provider_configs SET is_active = $1, priority = $2, updated_at = NOW() WHERE id = $3 RETURNING *',
      [is_active, priority, id]
    );
    const row = result.rows[0];
    delete row.api_key_encrypted;
    return row;
  });
}
