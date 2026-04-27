import { FastifyInstance, FastifyRequest, FastifyReply } from 'fastify';
import { pool } from '../db/index.js';
import { createHmac } from 'crypto';
import bcrypt from 'bcrypt';

const JWT_SECRET = process.env.JWT_SECRET || 'dev-jwt-secret-do-not-use-in-production';
const TOKEN_EXPIRY_SECONDS = 86400; // 24 hours

function base64UrlEncode(str: string): string {
  return Buffer.from(str).toString('base64url');
}

function base64UrlDecode(str: string): string {
  return Buffer.from(str, 'base64url').toString('utf8');
}

function signJwt(payload: Record<string, any>): string {
  const header = { alg: 'HS256', typ: 'JWT' };
  const now = Math.floor(Date.now() / 1000);
  const body = { ...payload, iat: now, exp: now + TOKEN_EXPIRY_SECONDS };

  const headerB64 = base64UrlEncode(JSON.stringify(header));
  const payloadB64 = base64UrlEncode(JSON.stringify(body));

  const signature = createHmac('sha256', JWT_SECRET)
    .update(`${headerB64}.${payloadB64}`)
    .digest('base64url');

  return `${headerB64}.${payloadB64}.${signature}`;
}

export function verifyJwt(token: string): Record<string, any> {
  const parts = token.split('.');
  if (parts.length !== 3) {
    throw new Error('Invalid token format');
  }

  const [headerB64, payloadB64, signature] = parts;

  const expectedSignature = createHmac('sha256', JWT_SECRET)
    .update(`${headerB64}.${payloadB64}`)
    .digest('base64url');

  if (signature !== expectedSignature) {
    throw new Error('Invalid token signature');
  }

  const payload = JSON.parse(base64UrlDecode(payloadB64));

  if (payload.exp && payload.exp < Math.floor(Date.now() / 1000)) {
    throw new Error('Token expired');
  }

  return payload;
}

export async function requireAuth(request: FastifyRequest, _reply: FastifyReply) {
  const authHeader = request.headers.authorization;
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    throw new Error('Unauthorized: missing or invalid Authorization header');
  }

  const token = authHeader.slice(7);
  try {
    const decoded = verifyJwt(token);
    // Attach user info to request for downstream use
    (request as any).user = decoded;
  } catch (err: any) {
    throw new Error('Unauthorized: ' + err.message);
  }
}

function sanitizeUser(user: Record<string, any>): Record<string, any> {
  // Whitelist: only expose safe fields
  return {
    id: user.id,
    email: user.email,
    name: user.name,
    role: user.role,
    created_at: user.created_at,
  };
}

export default async function authRoutes(app: FastifyInstance) {
  // POST /login
  // P1 SECURITY: no rate limiting on login endpoint — brute-force risk. Add rate limit before production.
  app.post('/login', async (request, reply) => {
    const { email, password } = request.body as { email?: string; password?: string };

    if (!email || !password) {
      return reply.status(400).send({ error: 'Email and password are required' });
    }

    const result = await pool.query('SELECT * FROM users WHERE email = $1', [email]);
    if (result.rows.length === 0) {
      return reply.status(401).send({ error: 'Invalid credentials' });
    }

    const user = result.rows[0];

    // Production-grade bcrypt password comparison
    const valid = await bcrypt.compare(password, user.password || '');
    if (!valid) {
      return reply.status(401).send({ error: 'Invalid credentials' });
    }

    const token = signJwt({
      sub: String(user.id),
      email: user.email,
      name: user.name,
      role: user.role,
    });

    return {
      token,
      user: sanitizeUser(user),
    };
  });

  // GET /me
  app.get('/me', { preHandler: requireAuth }, async (request, reply) => {
    const userPayload = (request as any).user;
    const userId = userPayload?.sub;

    if (!userId) {
      return reply.status(401).send({ error: 'Unauthorized' });
    }

    const result = await pool.query('SELECT * FROM users WHERE id = $1', [userId]);
    if (result.rows.length === 0) {
      return reply.status(404).send({ error: 'User not found' });
    }

    return sanitizeUser(result.rows[0]);
  });
}
