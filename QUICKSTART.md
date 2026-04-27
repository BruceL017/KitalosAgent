# Quick Start Guide

Get the Enterprise Agent running in **5–10 minutes** with zero real API keys.

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- [Git](https://git-scm.com/downloads)
- (Optional) [Node.js 20+](https://nodejs.org/) for local development
- (Optional) [Python 3.9+](https://python.org/) for local development

## 1. Clone

```bash
git clone <repo-url>
cd enterprise-agent
```

## 2. Configure

```bash
cp .env.example .env
```

**No edits required for mock mode.** The system uses mock providers and mock tool adapters by default.

If you want to test with a real LLM provider (optional):

```bash
# Edit .env and add your key
OPENAI_API_KEY=sk-your-real-key-here
```

## 3. Start

```bash
docker compose up --build
```

Wait for all services to become healthy (typically 30–60 seconds).

## 4. Verify

### Health Checks

```bash
curl http://localhost:3002/health   # API Server
curl http://localhost:8001/health   # Agent Runtime
```

### Login

Default admin credentials:

- **Email**: `admin@enterprise.local`
- **Password**: `admin123`

> ⚠️ Change this password immediately after first login in production.

```bash
curl -X POST http://localhost:3002/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@enterprise.local","password":"admin123"}'
```

### Web Console

Open http://localhost:3000 and log in with the credentials above.

## 5. Run a Demo Task

### Via API

```bash
# 1. Login and get token
TOKEN=$(curl -s -X POST http://localhost:3002/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@enterprise.local","password":"admin123"}' | \
  python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")

# 2. Create a task
curl -X POST http://localhost:3002/api/tasks \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "title": "Demo Task",
    "description": "A quick smoke test task",
    "goal": {"objective": "Generate a short report"}
  }'
```

### Via Web Console

1. Log in at http://localhost:3000
2. Click **New Task**
3. Enter an objective (e.g., "Generate a short report")
4. Submit and watch the task progress

## 6. Smoke Test

Run the automated end-to-end verification:

```bash
python3 smoke-test.py
```

This validates:
- Authentication and RBAC
- Task creation and execution
- Subagent collaboration
- Approval workflow
- Pause / resume / cancel
- Rollback and replay
- Event audit trail

## 7. Explore

| Resource | URL |
|----------|-----|
| Web Console | http://localhost:3000 |
| API Server | http://localhost:3002 |
| Agent Runtime | http://localhost:8001 |
| API Docs (Swagger) | http://localhost:8001/docs |

## Common Issues

### Port Already in Use

If `5433`, `6380`, `3002`, `8001`, or `3000` are occupied:

```bash
# Stop any existing containers
docker compose down

# Or change ports in docker-compose.yml
```

### Agent Runtime Shows "Not Configured"

This is expected in **mock mode**. The mock provider handles all requests without real API keys.

### Database Connection Refused

Ensure PostgreSQL is healthy before starting API Server:

```bash
docker compose logs -f postgres
```

### Task Stays in "pending"

The Agent Runtime polls for new tasks. In local dev, tasks are picked up within a few seconds. If not:

```bash
curl -X POST http://localhost:8001/api/tasks/{task_id}/execute
```

## Next Steps

- Read [DEPLOYMENT.md](DEPLOYMENT.md) for production setup
- Read [SECURITY.md](SECURITY.md) for security best practices
- Read [README.md](README.md) for full feature overview
