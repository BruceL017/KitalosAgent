import { FastifyInstance } from 'fastify';
import { pool } from '../db/index.js';

function _redactSecrets(obj: any): any {
  if (obj === null || obj === undefined) return obj;
  if (typeof obj === 'string') {
    // Redact common secret patterns in strings
    let s = obj;
    // sk-... (OpenAI-style keys)
    s = s.replace(/\bsk-[A-Za-z0-9]{20,}/g, '[REDACTED]');
    // ghp_... (GitHub tokens)
    s = s.replace(/\bghp_[A-Za-z0-9]{20,}/g, '[REDACTED]');
    // eyJ... (JWT-like)
    s = s.replace(/\beyJ[A-Za-z0-9_-]*\.?[A-Za-z0-9_-]*\.?[A-Za-z0-9_-]*/g, '[REDACTED]');
    return s;
  }
  if (Array.isArray(obj)) {
    return obj.map(_redactSecrets);
  }
  if (typeof obj === 'object') {
    const redacted: Record<string, any> = {};
    for (const [key, value] of Object.entries(obj)) {
      const lowerKey = key.toLowerCase();
      if (
        lowerKey.includes('api_key') ||
        lowerKey.includes('token') ||
        lowerKey.includes('secret') ||
        lowerKey.includes('password')
      ) {
        redacted[key] = '[REDACTED]';
      } else {
        redacted[key] = _redactSecrets(value);
      }
    }
    return redacted;
  }
  return obj;
}

export default async function auditRoutes(app: FastifyInstance) {
  // Query audit events with filters
  app.get('/task/:taskId', async (request, reply) => {
    const { taskId } = request.params as { taskId: string };
    const result = await pool.query(
      `SELECT * FROM task_events WHERE task_id = $1 ORDER BY sequence_number ASC`,
      [taskId]
    );
    return result.rows;
  });

  app.get('/events', async (request, reply) => {
    const { task_id, event_type, tool_name, risk_level, environment, status, limit = '100', offset = '0' } = request.query as any;

    let sql = `SELECT te.*, t.title as task_title, tc.tool_name, tc.risk_level as tool_risk_level
               FROM task_events te
               LEFT JOIN tasks t ON t.id = te.task_id
               LEFT JOIN tool_calls tc ON tc.task_id = te.task_id AND te.event_type = 'tool.called'
               WHERE 1=1`;
    const params: any[] = [];
    let pIdx = 1;

    if (task_id) {
      sql += ` AND te.task_id = $${pIdx++}`;
      params.push(task_id);
    }
    if (event_type) {
      sql += ` AND te.event_type = $${pIdx++}`;
      params.push(event_type);
    }
    if (tool_name) {
      sql += ` AND tc.tool_name = $${pIdx++}`;
      params.push(tool_name);
    }
    if (risk_level) {
      sql += ` AND tc.risk_level = $${pIdx++}`;
      params.push(risk_level);
    }
    if (environment) {
      sql += ` AND t.environment = $${pIdx++}`;
      params.push(environment);
    }
    if (status) {
      sql += ` AND t.status = $${pIdx++}`;
      params.push(status);
    }

    sql += ` ORDER BY te.created_at DESC LIMIT $${pIdx++} OFFSET $${pIdx++}`;
    params.push(parseInt(limit, 10), parseInt(offset, 10));

    const result = await pool.query(sql, params);
    return result.rows;
  });

  // Export audit as JSON
  app.get('/export/json', async (request, reply) => {
    const { task_id, event_type, tool_name, risk_level, environment, status } = request.query as any;

    let sql = `SELECT te.*, t.title as task_title, t.status as task_status, tc.tool_name, tc.risk_level as tool_risk_level, tc.input_params, tc.output_result
               FROM task_events te
               LEFT JOIN tasks t ON t.id = te.task_id
               LEFT JOIN tool_calls tc ON tc.task_id = te.task_id AND te.event_type = 'tool.called'
               WHERE 1=1`;
    const params: any[] = [];
    let pIdx = 1;

    if (task_id) {
      sql += ` AND te.task_id = $${pIdx++}`;
      params.push(task_id);
    }
    if (event_type) {
      sql += ` AND te.event_type = $${pIdx++}`;
      params.push(event_type);
    }
    if (tool_name) {
      sql += ` AND tc.tool_name = $${pIdx++}`;
      params.push(tool_name);
    }
    if (risk_level) {
      sql += ` AND tc.risk_level = $${pIdx++}`;
      params.push(risk_level);
    }
    if (environment) {
      sql += ` AND t.environment = $${pIdx++}`;
      params.push(environment);
    }
    if (status) {
      sql += ` AND t.status = $${pIdx++}`;
      params.push(status);
    }

    sql += ` ORDER BY te.created_at ASC`;

    const result = await pool.query(sql, params);
    reply.header('Content-Type', 'application/json');
    reply.header('Content-Disposition', `attachment; filename="audit_export_${new Date().toISOString()}.json"`);
    return {
      exported_at: new Date().toISOString(),
      filters: { task_id, event_type, tool_name, risk_level, environment, status },
      count: result.rows.length,
      events: _redactSecrets(result.rows),
    };
  });

  // Export audit as CSV
  app.get('/export/csv', async (request, reply) => {
    const { task_id, event_type, tool_name, risk_level, environment, status } = request.query as any;

    let sql = `SELECT te.id, te.task_id, te.event_type, te.payload, te.sequence_number, te.created_at,
                      t.title as task_title, t.status as task_status,
                      tc.tool_name, tc.risk_level as tool_risk_level, tc.input_params, tc.output_result, tc.execution_time_ms
               FROM task_events te
               LEFT JOIN tasks t ON t.id = te.task_id
               LEFT JOIN tool_calls tc ON tc.task_id = te.task_id AND te.event_type = 'tool.called'
               WHERE 1=1`;
    const params: any[] = [];
    let pIdx = 1;

    if (task_id) {
      sql += ` AND te.task_id = $${pIdx++}`;
      params.push(task_id);
    }
    if (event_type) {
      sql += ` AND te.event_type = $${pIdx++}`;
      params.push(event_type);
    }
    if (tool_name) {
      sql += ` AND tc.tool_name = $${pIdx++}`;
      params.push(tool_name);
    }
    if (risk_level) {
      sql += ` AND tc.risk_level = $${pIdx++}`;
      params.push(risk_level);
    }
    if (environment) {
      sql += ` AND t.environment = $${pIdx++}`;
      params.push(environment);
    }
    if (status) {
      sql += ` AND t.status = $${pIdx++}`;
      params.push(status);
    }

    sql += ` ORDER BY te.created_at ASC`;

    const result = await pool.query(sql, params);

    // CSV header
    const headers = ['id', 'task_id', 'task_title', 'task_status', 'event_type', 'tool_name', 'tool_risk_level', 'input_params', 'output_result', 'execution_time_ms', 'sequence_number', 'created_at', 'payload'];
    let csv = headers.join(',') + '\n';

    for (const row of result.rows) {
      const redactedRow = _redactSecrets(row);
      const cells = headers.map(h => {
        const val = redactedRow[h];
        if (val === null || val === undefined) return '';
        const str = typeof val === 'object' ? JSON.stringify(val) : String(val);
        // Escape quotes and wrap in quotes if contains comma or newline
        if (str.includes(',') || str.includes('\n') || str.includes('"')) {
          return '"' + str.replace(/"/g, '""') + '"';
        }
        return str;
      });
      csv += cells.join(',') + '\n';
    }

    reply.header('Content-Type', 'text/csv; charset=utf-8');
    reply.header('Content-Disposition', `attachment; filename="audit_export_${new Date().toISOString()}.csv"`);
    return csv;
  });
}
