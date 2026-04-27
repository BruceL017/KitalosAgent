# Enterprise Agent v0.4

企业级中控 Agent v0.4，具备 Web + CLI 双入口、Session + Task 双模型、跨会话记忆（pgvector 向量检索 + 真实 Embedding）、审批后继续执行、Replay/Audit/Rollback（真正执行补偿逻辑）、Agent Runtime、Skill 自我迭代与版本 diff、Subagent 协作、多模型 Provider 路由、真实 LLM 集成（SiliconFlow/OpenAI 兼容）、Mock 工具集成、MCP Gateway 安全白名单、最小 RBAC（admin/operator/viewer）、JWT 登录（Web + CLI）、权限策略、审批流、结构化事件日志（带 trace_id）、Metrics 预留和补偿式回滚能力。

## 系统架构

```
CLI / Web Console (React + Vite)
    ↓
API Server (Node.js + Fastify)
    ├── Auth / RBAC API (JWT)
    ├── Session / Conversation API
    ├── Task / Event / Replay API
    ├── Approval / Rollback API
    └── Memory / Skill / MCP / Audit API
    ↓
Agent Runtime (Python + FastAPI)
    ├── Provider Router (OpenAI / Claude / Gemini / DeepSeek / 智谱 / Kimi + Mock)
    ├── Memory Engine (session / global / procedural / episodic / semantic / performance + confidence gate)
    ├── Skill Engine (版本化 + 自动进化 + eval gate + 版本 diff)
    ├── Policy Engine (read_only / workspace_write / approval_required / admin_full_access)
    ├── Subagent Manager (product / operation / dev / data / security)
    ├── Rollback Engine (补偿式回滚 + dry-run)
    └── Tool Registry (GitHub / Lark / Supabase / Telegram / MCP with whitelist)
    ↓
PostgreSQL + Redis
```

## 技术栈

| 层级 | 技术 |
|------|------|
| Web Console | React 18 + TypeScript + Vite |
| API Server | Node.js + Fastify + WebSocket + pg + ioredis |
| Agent Runtime | Python 3.9+ + FastAPI + SQLAlchemy (async) + httpx |
| 数据库 | PostgreSQL 16 + pgvector + Redis 7 |
| 模型 | OpenAI / Claude / Gemini / DeepSeek / Zhipu / Kimi / SiliconFlow |
| Embedding | SiliconFlow Qwen/Qwen3-VL-Embedding-8B (OpenAI 兼容) |

## 快速启动

> ⚠️ **Security Warning**: Never commit real API keys, passwords, or secrets to this repository. Always use `.env` (ignored by git) and keep `.env.example` as a template with placeholders only.

### Mock Mode（默认，零配置）

The system works **out of the box without any real API keys**. Mock providers and mock tool adapters handle all requests with synthetic data.

### 方式一：Docker Compose（推荐）

```bash
cp .env.example .env
# No edits needed for mock mode. For real providers, see "Real Provider Mode" below.
docker compose up --build
```

**Services:**
| Service | URL | Description |
|---------|-----|-------------|
| Web Console | http://localhost:3000 | React frontend |
| API Server | http://localhost:3002 | REST API + WebSocket |
| Agent Runtime | http://localhost:8001 | Agent core + Swagger docs |
| Swagger UI | http://localhost:8001/docs | OpenAPI documentation |

### Real Provider Mode（可选）

To use real LLM providers or external integrations, edit `.env`:

```bash
# At least one provider required for real LLM calls
OPENAI_API_KEY=sk-your-real-key-here
OPENAI_BASE_URL=https://api.siliconflow.cn/v1
OPENAI_DEFAULT_MODEL=Pro/zai-org/GLM-4.7

# Optional external tools
# GITHUB_TOKEN=ghp_...
# LARK_APP_ID=cli_...
# LARK_APP_SECRET=...
```

### 方式二：本地开发（macOS 示例）

**1. 启动 PostgreSQL + Redis（Docker）**

```bash
docker run -d --name ea-postgres \
  -e POSTGRES_USER=ea_user -e POSTGRES_PASSWORD=ea_pass \
  -e POSTGRES_DB=enterprise_agent -p 5433:5432 \
  pgvector/pgvector:pg16

cat init.sql | PGPASSWORD=ea_pass psql -h localhost -p 5433 -U ea_user -d enterprise_agent
```

**2. 启动 API Server（端口 3002）**

```bash
cd packages/api-server
npm install
DATABASE_URL="postgres://ea_user:ea_pass@localhost:5433/enterprise_agent" \
  REDIS_URL="redis://localhost:6379" \
  AGENT_RUNTIME_URL="http://localhost:8001" \
  PORT=3002 npx tsx watch src/main.ts
```

**3. 启动 Agent Runtime（端口 8001）**

```bash
cd packages/agent-runtime
python3 -m venv .venv
source .venv/bin/activate
pip install -e "."
DATABASE_URL="postgresql+asyncpg://ea_user:ea_pass@localhost:5433/enterprise_agent" \
  REDIS_URL="redis://localhost:6379" \
  API_SERVER_URL="http://localhost:3002" \
  uvicorn src.main:app --reload --port 8001
```

**4. 启动 Web Console**

```bash
cd packages/web-console
npm install
VITE_API_URL=http://localhost:3002 npm run dev
```

**访问地址**
- Web Console: http://localhost:3000
- API Server: http://localhost:3002
- Agent Runtime: http://localhost:8001
- Swagger UI: http://localhost:8001/docs

## 环境变量

复制 `.env.example` 到 `.env` 并配置：

| 变量 | 说明 | 示例 |
|------|------|------|
| `DATABASE_URL` | PostgreSQL 连接串 | `postgres://ea_user:ea_pass@localhost:5433/enterprise_agent` |
| `REDIS_URL` | Redis 连接串 | `redis://localhost:6379` |
| `OPENAI_API_KEY` | OpenAI/SiliconFlow API Key | `sk-...` |
| `OPENAI_BASE_URL` | 自定义 base URL（SiliconFlow 等） | `https://api.siliconflow.cn/v1` |
| `OPENAI_DEFAULT_MODEL` | 默认对话模型 | `Pro/zai-org/GLM-4.7` |
| `EMBEDDING_MODEL` | Embedding 模型 | `Qwen/Qwen3-VL-Embedding-8B` |
| `JWT_SECRET` | JWT 签名密钥（生产环境必须修改） | `dev-jwt-secret-do-not-use-in-production` |
| `GITHUB_TOKEN` | GitHub 集成 | `ghp_...` |
| `LARK_APP_ID` / `LARK_APP_SECRET` | 飞书集成 | `cli_...` |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` | Supabase 集成 | `https://...` |
| `TELEGRAM_BOT_TOKEN` | Telegram 集成 | `...` |
| `INTERNAL_API_KEY` | Agent Runtime ↔ API Server 通信密钥 | `dev-internal-key-do-not-use-in-production` |
| `ENCRYPTION_KEY` | Secret 加密密钥（可选） | 32-byte Fernet key |

## Agent Run 状态机

```
PENDING → PLANNING → AWAITING_APPROVAL → EXECUTING → UPDATING_MEMORY → UPDATING_SKILL → EVALUATING → COMPLETED
   ↓         ↓            ↓                ↓              ↓                  ↓              ↓
PAUSED   FAILED      CANCELLED          RETRY         FAILED             FAILED           FAILED
```

- 支持 persisted plan_state（plan + current_step_index 写入 metadata）
- 支持多轮 approval resume（依次审批多个高风险工具）
- 支持失败重试（指数退避，最多 3 次）
- 所有状态转换写入 `task_events`，支持完整重放和调试
- Runtime 重启后任务状态不丢失（从 metadata 恢复）

## 权限模式

| 模式 | 说明 |
|------|------|
| `read_only` | 只能读记忆、文档、代码、数据库 |
| `workspace_write` | 可写测试产物、创建任务、执行测试库 SQL |
| `approval_required` | 生产/高风险/不可回滚操作需审批 |
| `admin_full_access` | 管理员临时高权限 |

## RBAC 角色

| 角色 | 权限 |
|------|------|
| `admin` | 全权限，可执行所有操作 |
| `operator` | workspace_write 级别，生产环境操作需审批 |
| `viewer` | 只读，不能创建任务或执行工具 |

登录方式：`POST /api/auth/login` → 获取 JWT → 在请求头中携带 `Authorization: Bearer <token>`。

## 标杆工作流验证

已通过 smoke test 验证：

1. ✅ **Bug 修复工作流** — 真实 LLM 规划 → 检索记忆 → 读取 SOP → 执行工具 → 生成 artifact → 记忆更新 → Skill 迭代
2. ✅ **竞品调研报告** — 真实 LLM 规划 → 调用 subagent → 汇总 → 写入 Lark 文档
3. ✅ **多视角反方观点** — 并行 subagent → 冲突消解 → 汇总报告
4. ✅ **审批流** — 高风险任务自动进入审批队列，resume 后从 persisted plan 继续
5. ✅ **Skill 回滚** — 版本化管理，支持回滚到历史版本
6. ✅ **真实 LLM 端到端** — SiliconFlow/OpenAI 兼容 API 接入，plan → tool_call → final_answer
7. ✅ **Memory 治理** — confidence gate 防止低质量记忆污染，eval_score 低时自动降权
8. ✅ **MCP 安全** — 白名单校验 + risk_level 检查，无 rollback 的高风险操作被阻断
9. ✅ **Audit 导出** — 按 task/tool/risk/status 查询并导出 JSON/CSV
10. ✅ **CLI 认证** — `agent login` → JWT 持久化 → 所有写操作自动携带 Bearer Token
11. ✅ **Web Console 登录** — 登录页 → localStorage 持久化 → 401 自动跳转登录

## CLI 使用方式

```bash
# 安装 CLI
cd apps/cli
npm link

# 登录（获取 JWT Token）
agent login admin@enterprise.local
# 提示输入密码: admin123

# 查看当前用户
agent whoami

# 创建并执行任务
agent task create "Fix login bug" -p high
agent task run 1

# 查看任务状态
agent task status 1
agent task events 1

# 审批
agent approvals
agent approve 1 -r "Approved for production"

# 回滚
agent rollback dry-run 1
agent rollback execute 1

# 退出登录
agent logout
```

## Smoke Test

```bash
# 确保服务已启动
python3 smoke-test.py
```

测试覆盖：健康检查、Provider 配置、任务创建与执行、事件流验证、Replay、记忆生成、Skill 迭代、审批流、真实 LLM 规划、RBAC 登录、Audit 导出。

## 测试

```bash
# Python 单元测试（Agent Runtime）
npm run test:python

# CLI 测试
npm run test:cli

# TypeScript 类型检查
npm run typecheck

# Smoke test
npm run smoke

# Docker Compose 配置检查
docker compose config
```

## Mock vs Real Capabilities

| Capability | Mock Mode | Real Provider Mode |
|------------|-----------|-------------------|
| LLM Planning | ✅ Mock responses | ✅ Real LLM (SiliconFlow/OpenAI/Claude/etc.) |
| Embedding | ✅ Mock vectors | ✅ Real embedding API |
| GitHub Integration | ✅ Mock data | Requires `GITHUB_TOKEN` |
| Lark Integration | ✅ Mock data | Requires `LARK_APP_ID/SECRET` |
| Supabase Integration | ✅ Mock data | Requires `SUPABASE_URL/KEY` |
| Telegram Integration | ✅ Mock data | Requires `TELEGRAM_BOT_TOKEN` |
| MCP Gateway | ✅ Mock responses | Requires MCP server config |
| Task Execution | ✅ Full workflow | ✅ Full workflow |
| RBAC / JWT | ✅ Works | ✅ Works |
| Audit / Replay | ✅ Works | ✅ Works |
| Rollback | ✅ Works | ✅ Works |

## 已知限制与风险

1. **Embedding 模型** — SiliconFlow embedding 已接入（`Qwen/Qwen3-VL-Embedding-8B`），但大规模向量检索性能待生产验证
2. **LLM 调用延迟** — 真实 LLM 规划耗时 10-30s，建议配置 timeout ≥ 60s；生产环境建议引入异步规划队列
3. **MCP Gateway** — v0.4 已实现安全白名单和 manifest 校验，真实 SSE/stdio transport 待后续增强
4. **Tool 适配器** — GitHub/Lark/Supabase/Telegram 在缺少 API Key 时返回 mock 数据，真实调用逻辑已保留
5. **Self Evolution 控制** — Skill 自动进化增加 eval gate（score < 0.6 不自动发布），生产环境建议增加人工审核环节
6. **多租户** — v0.4 为单租户设计，多租户 SaaS 不在本版本范围内
7. **JWT Secret** — MVP 使用环境变量 `JWT_SECRET`，生产环境必须使用强随机密钥并定期轮换

## 项目结构

```
enterprise-agent/
├── docker-compose.yml
├── init.sql                    # 数据库 schema + seed data
├── .env.example
├── smoke-test.py
├── README.md
└── packages/
    ├── web-console/            # React + Vite + TypeScript
    ├── api-server/             # Node.js + Fastify + TypeScript
    │   └── src/routes/
    │       └── auth.ts         # JWT 登录 + RBAC
    └── agent-runtime/          # Python + FastAPI
        └── src/
            ├── main.py
            ├── core/
            │   ├── provider_router.py    # 6 大模型供应商统一路由 + cost/token 统计 + embed_model
            │   ├── memory_engine.py      # 4 类记忆 + 向量检索 + confidence gate
            │   ├── skill_engine.py       # 版本化 + 自动进化 + eval gate + 版本 diff
            │   ├── policy_engine.py      # 4 种权限模式 + RBAC 角色
            │   ├── rollback_engine.py    # 补偿式回滚 + dry-run
            │   ├── subagent_manager.py   # 多角色 subagent
            │   ├── event_logger.py       # 结构化事件日志 + secret redaction + trace_id
            │   ├── secret_manager.py     # AES-GCM 加密
            │   └── models.py             # Pydantic 模型
            ├── adapters/
            │   ├── tool_registry.py      # 工具注册中心 + schema 校验
            │   ├── github_adapter.py     # GitHub 真实/Mock 适配
            │   ├── lark_adapter.py       # 飞书真实/Mock 适配
            │   ├── supabase_adapter.py   # Supabase 真实/Mock 适配
            │   ├── telegram_adapter.py   # Telegram 真实/Mock 适配
            │   └── mcp_gateway.py        # MCP 网关 + 安全白名单
            └── services/
                └── task_worker.py        # Agent Run 主状态机 + 结构化日志 + metrics
```

## License

MIT
