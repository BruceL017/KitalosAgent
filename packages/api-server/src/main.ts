import Fastify from 'fastify';
import cors from '@fastify/cors';
import websocket from '@fastify/websocket';
import 'dotenv/config';

import { pool, redis } from './db/index.js';
import tasksRoutes from './routes/tasks.js';
import eventsRoutes from './routes/events.js';
import skillsRoutes from './routes/skills.js';
import toolCallsRoutes from './routes/toolcalls.js';
import approvalsRoutes from './routes/approvals.js';
import memoriesRoutes from './routes/memories.js';
import providersRoutes from './routes/providers.js';
import rollbackRoutes from './routes/rollback.js';
import mcpRoutes from './routes/mcp.js';
import subagentsRoutes from './routes/subagents.js';
import sessionsRoutes from './routes/sessions.js';
import auditRoutes from './routes/audit.js';
import evalsRoutes from './routes/evals.js';
import authRoutes, { requireAuth, verifyJwt } from './routes/auth.js';

// WebSocket connection registry for real-time task event push
export const taskWsConnections: Map<string, Set<any>> = new Map();

const app = Fastify({
  logger: {
    level: 'info',
    transport: {
      target: 'pino-pretty',
      options: { colorize: true }
    }
  }
});

async function main() {
  // CORS: default '*' for dev; production MUST set CORS_ORIGIN to an explicit whitelist
  const corsOrigin = process.env.CORS_ORIGIN || '*';
  await app.register(cors, { origin: corsOrigin, credentials: true });
  await app.register(websocket);

  // Health check with DB and Redis connectivity
  app.get('/health', async () => {
    const checks: Record<string, any> = { status: 'ok', time: new Date().toISOString(), auth: { enabled: true } };
    // DB check
    try {
      await pool.query('SELECT 1');
      checks.db = { status: 'ok' };
    } catch (e: any) {
      checks.db = { status: 'error', error: e.message };
      checks.status = 'degraded';
    }
    // Redis check
    try {
      await redis.ping();
      checks.redis = { status: 'ok' };
    } catch (e: any) {
      checks.redis = { status: 'error', error: e.message };
      checks.status = 'degraded';
    }
    return checks;
  });

  // Global preHandler: protect specific write routes with auth
  app.addHook('preHandler', async (request, reply) => {
    const method = request.method;
    const routePath = (request as any).routerPath || request.url;

    // Internal service communication bypass
    const internalKey = process.env.INTERNAL_API_KEY;
    if (internalKey && request.headers['x-internal-key'] === internalKey) {
      return;
    }

    // MVP: protect listed write routes. GET read operations remain open.
    const protectedPatterns = [
      { prefix: '/api/tasks', methods: ['POST', 'PATCH'] },
      { prefix: '/api/approvals', methods: ['POST'] },
      { prefix: '/api/providers', methods: ['POST', 'PATCH'] },
      { prefix: '/api/rollback', methods: ['POST'] },
      { prefix: '/api/mcp', methods: ['POST', 'PATCH', 'DELETE'] },
      { prefix: '/api/skills', methods: ['POST', 'PATCH'] },
      { prefix: '/api/sessions', methods: ['POST', 'PATCH', 'DELETE'] },
      { prefix: '/api/evals', methods: ['POST'] },
      { prefix: '/api/events', methods: ['POST'] },
      { prefix: '/api/memories', methods: ['POST', 'PATCH', 'DELETE'] },
    ];

    const sensitiveGetPrefixes = [
      '/api/tasks',
      '/api/events',
      '/api/toolcalls',
      '/api/approvals',
      '/api/memories',
      '/api/skills',
      '/api/providers',
      '/api/rollback',
      '/api/mcp',
      '/api/sessions',
      '/api/audit',
      '/api/evals',
      '/api/subagents',
    ];

    const isProtectedWrite = protectedPatterns.some(p =>
      routePath.startsWith(p.prefix) && p.methods.includes(method)
    );
    const isSensitiveGet = method === 'GET' && sensitiveGetPrefixes.some(p => routePath.startsWith(p));
    const isWebSocket = routePath.startsWith('/ws/');

    if (isProtectedWrite || isSensitiveGet || isWebSocket) {
      await requireAuth(request, reply);
    }
  });

  // Routes
  await app.register(authRoutes, { prefix: '/api/auth' });
  await app.register(tasksRoutes, { prefix: '/api/tasks' });
  await app.register(eventsRoutes, { prefix: '/api/events' });
  await app.register(skillsRoutes, { prefix: '/api/skills' });
  await app.register(toolCallsRoutes, { prefix: '/api/toolcalls' });
  await app.register(approvalsRoutes, { prefix: '/api/approvals' });
  await app.register(memoriesRoutes, { prefix: '/api/memories' });
  await app.register(providersRoutes, { prefix: '/api/providers' });
  await app.register(rollbackRoutes, { prefix: '/api/rollback' });
  await app.register(mcpRoutes, { prefix: '/api/mcp' });
  await app.register(subagentsRoutes, { prefix: '/api/subagents' });
  await app.register(sessionsRoutes, { prefix: '/api/sessions' });
  await app.register(auditRoutes, { prefix: '/api/audit' });
  await app.register(evalsRoutes, { prefix: '/api/evals' });

  // WebSocket route for real-time task events
  app.get('/ws/tasks/:taskId', { websocket: true }, (connection, req) => {
    // JWT validation for WebSocket connections
    try {
      const token = (req as any).headers?.authorization?.replace('Bearer ', '') || (req.query as any)?.token;
      if (!token) {
        connection.socket.close(1008, 'Unauthorized: missing token');
        return;
      }
      verifyJwt(token);
    } catch (err: any) {
      connection.socket.close(1008, 'Unauthorized: ' + err.message);
      return;
    }

    const { taskId } = req.params as { taskId: string };
    if (!taskWsConnections.has(taskId)) {
      taskWsConnections.set(taskId, new Set());
    }
    const conns = taskWsConnections.get(taskId)!;
    conns.add(connection.socket);

    connection.socket.on('close', () => {
      conns.delete(connection.socket);
      if (conns.size === 0) {
        taskWsConnections.delete(taskId);
      }
    });

    // Send initial confirmation
    connection.socket.send(JSON.stringify({ type: 'connected', taskId }));
  });

  // Global error handler
  app.setErrorHandler((error, _request, reply) => {
    if (error.message && error.message.startsWith('Unauthorized')) {
      return reply.status(401).send({ error: error.message });
    }
    app.log.error(error);
    reply.status(500).send({ error: error.message || 'Internal Server Error' });
  });

  const PORT = Number(process.env.PORT || 3001);
  await app.listen({ port: PORT, host: '0.0.0.0' });
  console.log(`API Server listening on http://0.0.0.0:${PORT}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

// Graceful shutdown
process.on('SIGTERM', async () => {
  await app.close();
  await pool.end();
  process.exit(0);
});
