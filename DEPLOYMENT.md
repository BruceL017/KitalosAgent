# Enterprise Agent Deployment Guide

## 1. Prerequisites

- Docker Engine 24+ & Docker Compose v2+
- 4 CPU cores, 8GB RAM minimum (16GB recommended for real LLM workloads)
- 10GB free disk space
- Network access to LLM provider (SiliconFlow / OpenAI / etc.)

## 2. Quick Start (Docker Compose)

```bash
# Clone or copy the repository
cd enterprise-agent

# Create environment file
cp .env.example .env

# Edit .env — minimum required:
#   OPENAI_API_KEY=sk-your-key-here
#   OPENAI_BASE_URL=https://api.siliconflow.cn/v1
#   OPENAI_DEFAULT_MODEL=Pro/zai-org/GLM-4.7
#   EMBEDDING_MODEL=Qwen/Qwen3-VL-Embedding-8B
#   JWT_SECRET=$(openssl rand -hex 32)   # production only

# Start all services
docker compose up --build -d

# Check health
sleep 15
curl http://localhost:3002/health
curl http://localhost:8001/health

# View logs
docker compose logs -f api-server
docker compose logs -f agent-runtime
```

Access points:
- Web Console: http://localhost:3000
- API Server: http://localhost:3002
- Agent Runtime: http://localhost:8001

## 3. Production Deployment

### 3.1 Use `docker-compose.prod.yml` (create from template)

Key differences from dev compose:
- Remove `--reload` and `npm run dev`
- Use `npm run build` + `node dist/main.js` for API Server
- Use `uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4` for Agent Runtime
- Remove bind-mounted source volumes
- Add `restart: unless-stopped`
- Add non-root user
- Remove Postgres/Redis host port mappings

### 3.2 Reverse Proxy (nginx/traefik)

```nginx
server {
    listen 443 ssl;
    server_name agent.yourcompany.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://web-console:3000;
    }

    location /api/ {
        proxy_pass http://api-server:3001/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location /ws/ {
        proxy_pass http://api-server:3001;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

### 3.3 Environment Security

```bash
# Generate strong secrets
export JWT_SECRET=$(openssl rand -hex 32)
export ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
export POSTGRES_PASSWORD=$(openssl rand -hex 16)

# Never commit .env to version control
echo ".env" >> .gitignore

# Enable encryption requirement
export ENCRYPTION_KEY_REQUIRED=true
```

### 3.4 Database SSL

```yaml
# docker-compose.prod.yml
services:
  postgres:
    environment:
      POSTGRES_SSL_MODE: require
    volumes:
      - ./server.crt:/var/lib/postgresql/server.crt:ro
      - ./server.key:/var/lib/postgresql/server.key:ro
```

## 4. Local Development

```bash
# 1. Start DB + Redis
docker compose up postgres redis -d

# 2. Run init.sql
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent -f init.sql

# 3. API Server
cd packages/api-server
npm install
DATABASE_URL="postgres://ea_user:ea_pass@localhost:5433/enterprise_agent" \
  REDIS_URL="redis://localhost:6379" \
  AGENT_RUNTIME_URL="http://localhost:8001" \
  INTERNAL_API_KEY="dev-internal-key-do-not-use-in-production" \
  PORT=3002 npx tsx watch src/main.ts

# 4. Agent Runtime
cd packages/agent-runtime
source .venv/bin/activate
DATABASE_URL="postgresql+asyncpg://ea_user:ea_pass@localhost:5433/enterprise_agent" \
  REDIS_URL="redis://localhost:6379" \
  API_SERVER_URL="http://localhost:3002" \
  INTERNAL_API_KEY="dev-internal-key-do-not-use-in-production" \
  uvicorn src.main:app --reload --port 8001

# 5. Web Console
cd packages/web-console
npm install
VITE_API_URL=http://localhost:3002 npm run dev
```

## 5. Health Checks

| Endpoint | Expected |
|----------|----------|
| `GET /health` (API Server) | `{"status":"ok","db":{"status":"ok"},"redis":{"status":"ok"}}` |
| `GET /health` (Agent Runtime) | `{"status":"ok","db":{"status":"ok"},"providers":[...],"queue":{"running":true}}` |
| `GET /metrics` (Agent Runtime) | `{"status":"reserved"}` |

## 6. First-Time Setup

```bash
# 1. Create admin user (already seeded by init.sql)
#    admin@enterprise.local / admin123
#    CHANGE THIS PASSWORD IMMEDIATELY AFTER FIRST LOGIN

# 2. Configure LLM Provider (via Web Console or API)
curl -X POST http://localhost:3002/api/providers \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <jwt-token>" \
  -d '{
    "provider": "openai",
    "api_key_encrypted": "sk-your-key-here",
    "base_url": "https://api.siliconflow.cn/v1",
    "default_model": "Pro/zai-org/GLM-4.7",
    "priority": 10,
    "config": {"timeout": 60, "embed_model": "Qwen/Qwen3-VL-Embedding-8B"}
  }'

# 3. Verify provider health
curl http://localhost:8001/health
```

## 7. Upgrade Path

### v0.3 → v0.4
```bash
# 1. Backup database
docker compose exec postgres pg_dump -U ea_user enterprise_agent > backup_v03.sql

# 2. Pull new code
git pull origin main

# 3. Re-run init.sql (idempotent — uses IF NOT EXISTS)
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent -f init.sql

# 4. Restart services
docker compose down
docker compose up --build -d

# 5. Verify
curl http://localhost:3002/health
curl http://localhost:8001/health
```

## 8. Rollback Release

```bash
# 1. Stop current version
docker compose down

# 2. Restore database from backup
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent < backup_v03.sql

# 3. Checkout previous version
git checkout v0.3.0

# 4. Restart previous version
docker compose up --build -d
```

## 9. Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `api-server` healthcheck fails | Missing `curl` in container | Fixed in v0.4 Dockerfile |
| `agent-runtime` healthcheck fails | Missing `curl` in container | Fixed in v0.4 Dockerfile |
| `401 Unauthorized` on all POST | JWT auth enabled, not logged in | Run `agent login` or log in via Web Console |
| `Connection refused` to postgres | Container not ready | Wait for `postgres` healthcheck green |
| Tasks stuck in `pending` | Agent Runtime not running | Check `agent-runtime` logs |
| LLM timeout | Provider slow or rate limited | Increase `timeout` in provider config; check provider stats |
| Embedding 400 | Wrong embedding model for provider | Set correct `embed_model` in provider config |
