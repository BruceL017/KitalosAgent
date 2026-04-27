# Enterprise Agent Operations Runbook

## 1. Daily Operations

### Check System Health

```bash
# Quick health check
curl -s http://localhost:3002/health | jq
curl -s http://localhost:8001/health | jq

# Check all containers
docker compose ps

# View recent logs
docker compose logs --tail=100 api-server
docker compose logs --tail=100 agent-runtime
```

### Monitor Provider Status

```bash
# Via API Server
curl -s http://localhost:3002/api/providers/status

# Via Agent Runtime
curl -s http://localhost:8001/health | jq '.provider_health'
```

Expected:
- `configured: true` for real providers
- `ok: true` and `latency_ms < 5000` for healthy providers
- Mock provider always `ok: true`

### Review Pending Approvals

```bash
# CLI
agent login admin@enterprise.local
agent approvals

# Or Web Console: http://localhost:3000/approvals
```

## 2. Troubleshooting

### Task Stuck in `pending` or `planning`

```bash
# 1. Check if Agent Runtime is running
curl http://localhost:8001/health | jq '.queue.running'

# 2. Check if task was published to Redis
docker compose exec redis redis-cli LRANGE task:queue 0 10

# 3. Check Agent Runtime logs
docker compose logs --tail=50 agent-runtime

# 4. Manually re-queue if needed
curl -X POST http://localhost:8001/api/tasks/{task_id}/execute \
  -H "Authorization: Bearer <token>"
```

### Task Stuck in `waiting_approval`

```bash
# List pending approvals
curl -s http://localhost:3002/api/approvals/pending | jq

# Approve via API
curl -X POST http://localhost:3002/api/approvals/{id}/approve \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Approved by ops"}'

# Or reject
curl -X POST http://localhost:3002/api/approvals/{id}/reject \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Too risky"}'
```

### Provider Failure / Fallback Loop

```bash
# Check provider stats
curl -s http://localhost:8001/health | jq '.providers'

# Symptoms:
# - latency_ms: null or very high
# - last_error: "timeout", "rate_limited", "auth_error"
#
# Fixes:
# 1. Auth error: rotate API key, update provider config
# 2. Rate limited: increase rate_limit_window / rate_limit_max in provider config
# 3. Timeout: increase timeout in provider config
# 4. Network: check connectivity to provider base_url

# Update provider config
curl -X PATCH http://localhost:3002/api/providers/{id} \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"config": {"timeout": 120, "rate_limit_max": 50}}'
```

### Database Connection Errors

```bash
# Check PostgreSQL health
docker compose exec postgres pg_isready -U ea_user

# Check connection pool usage (if exposed)
# API Server and Agent Runtime both use connection pooling
# If pool exhausted, restart services:
docker compose restart api-server agent-runtime

# Check for locks
docker compose exec postgres psql -U ea_user -d enterprise_agent -c "
SELECT pid, state, query_start, query 
FROM pg_stat_activity 
WHERE state = 'active' AND query_start < NOW() - INTERVAL '5 minutes';
"
```

### Redis Connection Errors

```bash
# Check Redis
docker compose exec redis redis-cli ping

# Check memory usage
docker compose exec redis redis-cli INFO memory

# If Redis is down, task queue and WebSocket pub/sub will fail
# Restart:
docker compose restart redis
```

### High Disk Usage

```bash
# Check Docker volumes
docker system df -v

# Check PostgreSQL size
docker compose exec postgres psql -U ea_user -d enterprise_agent -c "
SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(tablename)) 
FROM pg_tables 
WHERE schemaname = 'public' 
ORDER BY pg_total_relation_size(tablename) DESC;
"

# Cleanup old events if retention policy allows
# See BACKUP_RESTORE.md for retention policy
```

## 3. Emergency Procedures

### Stop All Agent Execution Immediately

```bash
# Pause all running tasks
docker compose stop agent-runtime

# Or graceful:
curl -X POST http://localhost:8001/api/shutdown  # if implemented
```

### Disable a Dangerous Tool

```bash
# MCP: disable server
curl -X PATCH http://localhost:3002/api/mcp/{server_id} \
  -H "Authorization: Bearer <token>" \
  -d '{"is_active": false}'

# Built-in tools: modify risk_level in database (no runtime API yet)
docker compose exec postgres psql -U ea_user -d enterprise_agent -c "
-- Example: set all supabase tools to require approval
-- (This is a schema-level change; document it)
"
```

### Rotate Compromised Secret

```bash
# 1. Identify compromised secret (provider key, JWT secret, etc.)

# 2. For provider key:
#    - Generate new key at provider dashboard
#    - Update via API or DB
#    - Restart agent-runtime

# 3. For JWT secret:
#    - Generate new secret: openssl rand -hex 32
#    - Update .env
#    - Restart api-server
#    - All users must re-login

# 4. For DB password:
#    - Update PostgreSQL password
#    - Update .env DATABASE_URL
#    - Restart all services
```

### Rollback a Bad Release

```bash
# See DEPLOYMENT.md Section 8
# Quick version:
docker compose down
git checkout <previous-tag>
docker compose up --build -d
```

## 4. Performance Monitoring

### Key Metrics to Watch

| Metric | Warning Threshold | Critical Threshold |
|--------|-------------------|-------------------|
| API Server response time | > 500ms | > 2000ms |
| Agent Runtime queue depth | > 10 | > 50 |
| Provider latency | > 10s | > 30s |
| Provider error rate | > 5% | > 20% |
| DB connections | > 80% pool | Pool exhausted |
| Redis memory | > 80% | > 95% |
| Task failure rate | > 10% | > 30% |

### Log Aggregation

Structured logs include:
- `task_id`
- `session_id`
- `trace_id`
- `tool_name`
- `provider`
- `risk_level`

Example grep:
```bash
# Find all failures for a task
docker compose logs agent-runtime | grep "task_id=42"

# Find provider errors
docker compose logs agent-runtime | grep "provider.*error"

# Find policy blocks
docker compose logs agent-runtime | grep "policy_blocked"
```

## 5. Maintenance Windows

### Scheduled Maintenance Checklist

1. **Before**:
   - Announce maintenance window
   - Pause new task creation
   - Complete or cancel in-flight tasks
   - Take backup

2. **During**:
   - `docker compose down`
   - Apply changes (code, config, schema)
   - `docker compose up --build -d`
   - Run health checks
   - Run smoke-test.py

3. **After**:
   - Verify `/health` on all services
   - Submit a test task
   - Monitor for 30 minutes
   - Announce completion

## 6. Contact & Escalation

| Issue Type | First Responder | Escalation |
|-----------|-----------------|------------|
| Service down | On-call engineer | Engineering lead |
| Security incident | Security team | CISO / CTO |
| Data loss | DBA / SRE | Engineering lead |
| Provider outage | On-call engineer | Vendor support |
| Failed high-risk task | Task owner | Engineering lead |

## 7. Known Issues & Workarounds

| Issue | Workaround | Fix Planned |
|-------|-----------|-------------|
| Real LLM planning 10-30s | Increase timeout to 60s+ | Async planning queue |
| Embedding API 400 on some providers | Falls back to keyword matching | Provider-specific embed_model config |
| Lark/Supabase/GitHub/Telegram are mock | Configure real API keys in .env | Always supported via adapter |
| MCP transport not implemented | Use mock gateway + whitelist | SSE/stdio transport |
| Plaintext passwords (MVP) | Change default password; use bcrypt before prod | bcrypt migration |
| No rate limit on login | Add nginx rate limit or WAF | Fastify rate-limit plugin |
