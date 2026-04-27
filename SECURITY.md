# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please report it responsibly:

1. **Do NOT open a public GitHub issue** for security vulnerabilities.
2. Email the maintainers at `security@enterprise-agent.local` with:
   - A description of the vulnerability
   - Steps to reproduce (if applicable)
   - Potential impact assessment
   - Suggested fix (if any)

We aim to respond within 48 hours and will coordinate a disclosure timeline with you.

## Supported Versions

| Version | Supported          |
|---------|-------------------|
| v0.4.x  | :white_check_mark: Active development |
| < v0.4  | :x: No longer supported |

## Security Practices

### Never Commit Secrets

**DO NOT** commit the following to this repository:

- API keys (OpenAI, Anthropic, Gemini, DeepSeek, etc.)
- JWT secrets or encryption keys
- Database passwords
- OAuth client secrets
- Webhook secrets
- Private SSH keys
- Bearer tokens or session cookies
- Production hostnames, IPs, or internal URLs

Always use `.env` (ignored by git) and reference `.env.example` for required variables.

### Default Security Configuration

This project ships with secure defaults:

- **Mock providers** are enabled by default. Real API calls require explicit configuration.
- **Mock tool adapters** return synthetic data when real credentials are absent.
- **RBAC** requires JWT authentication for write operations and sensitive reads.
- **CORS** is restricted to configurable origins (see `CORS_ORIGIN` in `.env`).
- **Approval flow** gates high-risk tool calls (`write`, `delete`, `deploy`).
- **Structured logs** automatically redact secrets (`sk-...`, `ghp_...`, `eyJ...` JWTs).
- **Audit trail** records all task events, tool calls, and state transitions.

### Production Deployment Checklist

Before deploying to production:

1. [ ] Replace all placeholder secrets in `.env` with strong, randomly generated values
2. [ ] Set `JWT_SECRET` to a cryptographically random string (≥ 32 bytes)
3. [ ] Set `INTERNAL_API_KEY` to a unique, random shared secret
4. [ ] Change the default admin password immediately after first login
5. [ ] Configure `CORS_ORIGIN` to your exact production domain(s)
6. [ ] Enable TLS/HTTPS termination at the reverse proxy
7. [ ] Restrict PostgreSQL and Redis access to internal networks
8. [ ] Enable database backup automation
9. [ ] Review and tighten RBAC roles for your organization
10. [ ] Enable rate limiting at the API gateway
11. [ ] Use a dedicated secret manager (e.g., HashiCorp Vault, AWS Secrets Manager) instead of `.env` files

### Secret Management

For production, replace the inline `.env` approach with a dedicated secret manager:

- **Development**: `.env` file (never committed)
- **Staging**: Environment-specific secret manager or CI/CD secrets
- **Production**: Enterprise secret manager with rotation policies

### High-Risk Operations

The following operations require approval by default:

- Writing to external systems (Lark docs, GitHub repos, Supabase)
- Deleting resources
- Deploying changes
- MCP gateway calls outside the whitelist

Configure `permission_mode` per task or globally via policy engine.
