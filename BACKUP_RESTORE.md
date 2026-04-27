# Enterprise Agent Backup & Restore Guide

## 1. What to Back Up

| Component | Priority | Method |
|-----------|----------|--------|
| PostgreSQL database | **Critical** | `pg_dump` |
| Redis data | High | RDB snapshot / AOF |
| `.env` file | **Critical** | File copy |
| Provider configs (if not in DB) | Medium | DB already includes these |
| Skill / SOP / Workflow versions | Medium | DB already includes these |
| Artifacts (file system or S3) | Low | Local: `tar`; S3: bucket versioning |

## 2. Automated Backup Script

```bash
#!/bin/bash
# backup.sh — run daily via cron or CI

set -e
BACKUP_DIR="/opt/backups/enterprise-agent"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p "$BACKUP_DIR"

# PostgreSQL
docker compose exec -T postgres pg_dump -U ea_user enterprise_agent \
  | gzip > "$BACKUP_DIR/db_$DATE.sql.gz"

# Redis (if using RDB)
docker compose exec redis redis-cli BGSAVE
sleep 2
docker cp "$(docker compose ps -q redis):/data/dump.rdb" "$BACKUP_DIR/redis_$DATE.rdb"

# .env
cp .env "$BACKUP_DIR/env_$DATE"

# Cleanup: keep last 30 days
find "$BACKUP_DIR" -name "db_*.sql.gz" -mtime +30 -delete
find "$BACKUP_DIR" -name "redis_*.rdb" -mtime +30 -delete
find "$BACKUP_DIR" -name "env_*" -mtime +30 -delete

echo "Backup complete: $BACKUP_DIR/db_$DATE.sql.gz"
```

## 3. Manual Backup

```bash
# Database
docker compose exec postgres pg_dump -U ea_user enterprise_agent > ea_backup_$(date +%Y%m%d).sql

# .env
cp .env .env.backup.$(date +%Y%m%d)

# Docker volumes (nuclear option)
docker run --rm -v enterprise-agent_postgres_data:/data -v $(pwd):/backup alpine tar czf /backup/postgres_volume_$(date +%Y%m%d).tar.gz /data
```

## 4. Restore Database

```bash
# 1. Stop services
docker compose down

# 2. Drop and recreate database (DESTRUCTIVE — verify backup first!)
docker compose up postgres -d
sleep 5
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -c "DROP DATABASE IF EXISTS enterprise_agent;"
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -c "CREATE DATABASE enterprise_agent;"

# 3. Restore from backup
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent < ea_backup_20260426.sql

# 4. Verify schema
PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent -c "\dt"

# 5. Restart all services
docker compose up -d

# 6. Health check
curl http://localhost:3002/health
curl http://localhost:8001/health
```

## 5. Point-in-Time Recovery (PITR)

If PostgreSQL WAL archiving is enabled:

```bash
# Stop DB
docker compose stop postgres

# Restore base backup
# ... (restore base backup to data directory)

# Create recovery signal
touch postgres_data/recovery.signal

# Set recovery target in postgresql.conf:
#   recovery_target_time = '2026-04-26 14:00:00'
#   recovery_target_action = 'promote'

# Start DB
docker compose start postgres
```

## 6. Data Retention Policy

| Data Type | Retention | Action |
|-----------|-----------|--------|
| `task_events` | 90 days | Archive old events to cold storage |
| `tool_calls` | 90 days | Archive with audit requirements |
| `eval_runs` | 1 year | Aggregate metrics then archive |
| `memories` | Forever | Never delete; use `is_active=FALSE` to hide |
| `skill_versions` | Forever | Keep all versions for rollback |
| `artifacts` | 1 year | Archive to S3 after 1 year |
| `pitfall_library` | Forever | Keep for institutional knowledge |

## 7. Migration Safety

`init.sql` is designed to be **idempotent**:
- All `CREATE TABLE` use `IF NOT EXISTS`
- All `CREATE INDEX` use `IF NOT EXISTS` (fixed in v0.4)
- Seed data uses `ON CONFLICT DO NOTHING`
- Column additions use `information_schema` guards

**Never** run `DROP TABLE` or `TRUNCATE` in production migrations.

## 8. Disaster Recovery Runbook

### Scenario: Complete database loss

1. **Assess**: Confirm data loss scope (full DB vs. single table)
2. **Stop writes**: `docker compose stop api-server agent-runtime`
3. **Restore**: Follow Section 4 above
4. **Verify**: Run smoke-test.py against restored instance
5. **Resume**: `docker compose start api-server agent-runtime`
6. **Notify**: Inform users of any lost in-flight tasks

### Scenario: Accidental task deletion

```sql
-- If tasks table has soft-delete (future enhancement)
-- Currently no soft-delete; restore from backup only
```

### Scenario: Provider key compromise

1. Rotate key at provider dashboard
2. Update `.env` with new key
3. Update provider config via API: `PATCH /api/providers/:id`
4. Restart agent-runtime: `docker compose restart agent-runtime`
5. Verify health: `curl http://localhost:8001/health`

## 9. Backup Verification

Test backups monthly:

```bash
# Spin up temporary Postgres
docker run -d --name ea-backup-test -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -p 5434:5432 postgres:16
sleep 5

# Restore backup
PGPASSWORD=test psql -h localhost -p 5434 -U test -d postgres < ea_backup_latest.sql

# Spot-check: count tables, verify seed data
PGPASSWORD=test psql -h localhost -p 5434 -U test -c "SELECT COUNT(*) FROM tasks;"

# Cleanup
docker rm -f ea-backup-test
```
