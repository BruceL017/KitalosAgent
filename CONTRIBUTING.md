# Contributing to Enterprise Agent

Thank you for your interest in contributing! This document outlines the development workflow, code standards, and testing requirements.

## Development Setup

### Prerequisites

- Node.js 20+ and pnpm
- Python 3.9+ and uv/pip
- Docker and Docker Compose

### Clone and Install

```bash
git clone <repo-url>
cd enterprise-agent

# Install Node.js dependencies
pnpm install

# Install Python dependencies
cd packages/agent-runtime
python3 -m venv .venv
source .venv/bin/activate
pip install -e "."
cd ../..
```

### Environment Configuration

```bash
cp .env.example .env
# Edit .env if you want to test with real providers (optional)
```

**Note**: The system works fully in **mock mode** without any real API keys.

## Project Structure

```
enterprise-agent/
├── packages/
│   ├── web-console/      # React + Vite frontend
│   ├── api-server/       # Node.js + Fastify backend
│   └── agent-runtime/    # Python + FastAPI agent core
├── init.sql              # Database schema and seed data
├── docker-compose.yml    # Local orchestration
├── smoke-test.py         # End-to-end verification
└── docs/                 # Additional documentation
```

## Running Locally

### Option 1: Docker Compose (Recommended)

```bash
docker compose up --build
```

Services:
- Web Console: http://localhost:3000
- API Server: http://localhost:3002
- Agent Runtime: http://localhost:8001

### Option 2: Manual Startup

```bash
# Terminal 1: PostgreSQL + Redis
docker compose up postgres redis

# Terminal 2: API Server
cd packages/api-server
npm run dev

# Terminal 3: Agent Runtime
cd packages/agent-runtime
source .venv/bin/activate
python -m src.main

# Terminal 4: Web Console
cd packages/web-console
npm run dev
```

## Testing

### Unit Tests

```bash
# Python tests (agent-runtime)
cd packages/agent-runtime
source .venv/bin/activate
python -m pytest tests/ -v

# TypeScript type check (all packages)
npm run typecheck
```

### End-to-End Smoke Test

```bash
# Requires all services running
python3 smoke-test.py
```

### Build Verification

```bash
# Build all packages
npm run build

# Verify Docker Compose configuration
docker compose config
```

## Code Standards

### TypeScript / Node.js

- Use strict TypeScript (`strict: true`)
- Prefer `async/await` over callbacks
- Use Fastify schema validation for all routes
- Never hardcode secrets; always use `process.env`

### Python

- Follow PEP 8
- Use type hints for public functions
- Prefer `async` SQLAlchemy sessions
- Use structured logging with `trace_id` context

### Secret Redaction

All logs and API responses must redact secrets. Patterns:
- `sk-[A-Za-z0-9]{20,}` → `[REDACTED]`
- `ghp_[A-Za-z0-9]{20,}` → `[REDACTED]`
- `eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*` → `[REDACTED]`

## Pull Request Process

1. Fork the repository and create a feature branch
2. Ensure all tests pass locally
3. Update relevant documentation
4. Open a PR with a clear description of changes
5. Address review feedback

## Commit Message Convention

Use conventional commits:

```
feat: add new approval workflow
test: add rollback dry-run test case
docs: update deployment guide
fix: resolve JWT expiration edge case
security: harden MCP gateway whitelist
```

## Questions?

Open a GitHub Discussion or reach out via the project's communication channels.
