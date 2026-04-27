# Changelog

All notable changes to the Enterprise Agent project.

## [v0.4.0] - 2026-04-26

### Added
- JWT authentication (`/api/auth/login`, `/api/auth/me`) with HS256
- RBAC with 3 roles: `admin`, `operator`, `viewer`
- Auth middleware protecting all write operations and sensitive read endpoints
- WebSocket JWT validation on `/ws/tasks/:taskId`
- CLI auth commands: `agent login`, `agent logout`, `agent whoami`
- Web Console login page with localStorage token persistence
- Independent embedding model configuration (`EMBEDDING_MODEL` env var)
- Memory confidence gate (rejects if confidence < 0.3 or content < 10 chars)
- Eval score gating for skill auto-evolve (blocks publish if score < 0.6)
- Skill version diff (`get_version_diff()`)
- Trace ID injection in all events (`task_id`, `session_id`, `trace_id`)
- Metrics endpoint (`/metrics`) reserved for Prometheus
- TaskWorker counters (tasks_processed, tasks_failed, tools_executed, approvals_requested)
- Docker Compose healthchecks for all services
- Comprehensive delivery documentation: DEPLOYMENT.md, RUNBOOK.md, BACKUP_RESTORE.md, SECURITY_REVIEW.md, UAT_REPORT.md

### Security
- Replaced real API key in `.env.example` with placeholder
- Expanded auth middleware to cover all state-mutating endpoints
- Added GET auth protection for sensitive data endpoints
- Added CORS configuration via `CORS_ORIGIN` environment variable
- Unified secret redaction across events, logs, artifacts, audit exports, LLM prompts
- Filtered `api_key_encrypted` from all provider API responses
- MCP security gate with whitelist and risk-level checks
- Replaced MCP unsafe reflection with explicit action whitelist
- Filtered sensitive fields (`env`, `command`, `auth_config`) from MCP responses
- Added `_redactSecrets()` to audit JSON/CSV export
- Added `redact_secrets()` to artifact generation, task errors, and LLM prompt memories
- Aligned event logger secret patterns with task_worker patterns
- Documented bcrypt migration path for plaintext passwords

### Fixed
- Agent Runtime Dockerfile missing `curl` for healthcheck
- API Server Dockerfile (alpine) missing `curl` for healthcheck
- web-console service missing healthcheck in docker-compose.yml
- smoke-test.py not exiting on login failure (would cause 401 cascade)
- `sanitizeUser` blacklist approach → whitelist approach

### Infrastructure
- `init.sql` uses `IF NOT EXISTS` for all CREATE statements
- Seed data uses `ON CONFLICT DO NOTHING`
- Added `CREATE INDEX IF NOT EXISTS` guards
- Package.json unified `test` and `build` scripts

## [v0.3.0] - 2026-04-25

### Added
- Real LLM Provider integration (SiliconFlow OpenAI-compatible)
- Mock fallback when no API key configured
- Provider usage stats (calls, tokens, errors, latency)
- Rate limiting per provider
- Error classification (timeout, rate_limited, auth_error, etc.)
- Cost estimation per call
- Secret redaction in events and logs
- High-risk tool rollback enforcement
- Structured logging replacing all print statements
- Health check enhancements (DB, Redis, Provider, Queue)
- Docker Compose healthcheck directives
- `.env.example` port alignment
- Runtime restart task recovery from metadata
- Multi-approval resume with persisted plan_state

### Fixed
- Database default port mismatch (5432 → 5433)
- API Server default port mismatch (3001 → 3002)
- Mock plan objective extraction pollution
- Plan format robustness (markdown code blocks, nested JSON)
- Event sequence monotonicity

## [v0.2.0] - 2026-04-24

### Added
- Session + Task dual model
- Cross-session memory with pgvector vector search
- Approval flow with resume
- Replay / Audit / Rollback engine
- Skill auto-evolution
- Subagent manager (product/operation/dev/data/security)
- Multi-provider router (OpenAI/Claude/Gemini/DeepSeek/Zhipu/Kimi)
- Policy Engine (4 permission modes)
- Tool Registry with JSON Schema validation
- MCP Gateway interface
- Web Console (React + Vite)
- CLI (Node.js + Commander)
- Event Logger with Redis pub/sub

## [v0.1.0] - 2026-04-23

### Added
- Monorepo initialization
- PostgreSQL + pgvector schema
- API Server skeleton (Fastify)
- Agent Runtime skeleton (FastAPI)
- Basic task execution loop
- Mock provider adapter
- File write adapter
