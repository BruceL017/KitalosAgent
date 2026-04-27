-- Enterprise Agent v0.1 Schema
-- ============================================
-- Extensions
-- ============================================
DO $$
BEGIN
  CREATE EXTENSION IF NOT EXISTS vector;
EXCEPTION WHEN OTHERS THEN
  RAISE NOTICE 'pgvector extension not available, skipping';
END $$;

-- ============================================
-- Users
-- ============================================
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password VARCHAR(255),
    name VARCHAR(255) NOT NULL,
    role VARCHAR(50) DEFAULT 'admin',
    permissions JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- Provider Configs (模型供应商配置)
-- ============================================
CREATE TABLE IF NOT EXISTS provider_configs (
    id SERIAL PRIMARY KEY,
    provider VARCHAR(100) UNIQUE NOT NULL,
    -- openai, claude, gemini, deepseek, zhipu, kimi
    api_key_encrypted TEXT NOT NULL,
    base_url TEXT,
    default_model VARCHAR(100),
    priority INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    config JSONB DEFAULT '{}',
    -- timeout, max_retries, rate_limit 等
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- Sessions
-- ============================================
CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500),
    status VARCHAR(50) DEFAULT 'active',
    -- active, archived, closed
    context JSONB DEFAULT '{}',
    metadata JSONB DEFAULT '{}',
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_sessions_status ON sessions(status);
CREATE INDEX idx_sessions_created_at ON sessions(created_at);

-- ============================================
-- Session Messages
-- ============================================
CREATE TABLE IF NOT EXISTS session_messages (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL,
    -- system, user, assistant, tool
    content TEXT,
    tool_calls JSONB DEFAULT '[]',
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_session_messages_session_id ON session_messages(session_id);
CREATE INDEX idx_session_messages_created_at ON session_messages(created_at);

-- ============================================
-- Tasks
-- ============================================
CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, planning, awaiting_approval, executing, paused, completed, failed, cancelled
    current_state VARCHAR(50) DEFAULT 'pending',
    priority VARCHAR(20) DEFAULT 'medium',
    goal JSONB DEFAULT '{}',
    context JSONB DEFAULT '{}',
    result JSONB DEFAULT '{}',
    metadata JSONB DEFAULT '{}',
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    permission_mode VARCHAR(50) DEFAULT 'workspace_write',
    -- read_only, workspace_write, approval_required, admin_full_access
    created_by INTEGER REFERENCES users(id),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_state ON tasks(current_state);
CREATE INDEX idx_tasks_created_at ON tasks(created_at);

-- ============================================
-- Session Task Links
-- ============================================
CREATE TABLE IF NOT EXISTS session_task_links (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(session_id, task_id)
);

-- ============================================
-- Task Events
-- ============================================
CREATE TABLE IF NOT EXISTS task_events (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    subagent_id INTEGER,
    -- 如果是 subagent 产生的事件
    event_type VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    sequence_number INTEGER NOT NULL,
    parent_event_id INTEGER REFERENCES task_events(id),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_task_events_task_id ON task_events(task_id);
CREATE INDEX idx_task_events_type ON task_events(event_type);
CREATE INDEX idx_task_events_seq ON task_events(task_id, sequence_number);

-- ============================================
-- Tool Calls
-- ============================================
CREATE TABLE IF NOT EXISTS tool_calls (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    subagent_id INTEGER,
    tool_name VARCHAR(255) NOT NULL,
    risk_level VARCHAR(20) DEFAULT 'low',
    environment VARCHAR(50) DEFAULT 'test',
    input_params JSONB NOT NULL DEFAULT '{}',
    output_result JSONB DEFAULT '{}',
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, running, success, failed, timeout, cancelled, awaiting_approval
    error_message TEXT,
    execution_time_ms INTEGER,
    rollback_plan JSONB DEFAULT '{}',
    approval_id INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX idx_tool_calls_task_id ON tool_calls(task_id);
CREATE INDEX idx_tool_calls_status ON tool_calls(status);

-- ============================================
-- Approvals
-- ============================================
CREATE TABLE IF NOT EXISTS approvals (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tool_call_id INTEGER REFERENCES tool_calls(id),
    approval_type VARCHAR(100) NOT NULL,
    requested_by INTEGER REFERENCES users(id),
    approved_by INTEGER REFERENCES users(id),
    status VARCHAR(50) DEFAULT 'pending',
    reason TEXT,
    expires_at TIMESTAMPTZ,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_approvals_task_id ON approvals(task_id);
CREATE INDEX idx_approvals_status ON approvals(status);

-- ============================================
-- Rollback Plans
-- ============================================
CREATE TABLE IF NOT EXISTS rollback_plans (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tool_call_id INTEGER REFERENCES tool_calls(id),
    strategy VARCHAR(100) NOT NULL,
    plan_payload JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(50) DEFAULT 'active',
    -- active, executed, failed, obsolete
    execution_result JSONB DEFAULT '{}',
    executed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_rollback_plans_task_id ON rollback_plans(task_id);

-- ============================================
-- Memories
-- ============================================
CREATE TABLE IF NOT EXISTS memories (
    id SERIAL PRIMARY KEY,
    memory_type VARCHAR(50) NOT NULL,
    -- episodic, semantic, procedural, performance
    content TEXT NOT NULL,
    embedding VECTOR(1536),
    -- pgvector 向量类型，相似度检索核心字段
    source_task_id INTEGER REFERENCES tasks(id),
    source_event_id INTEGER REFERENCES task_events(id),
    scope VARCHAR(100) DEFAULT 'global',
    confidence DECIMAL(3,2) DEFAULT 1.00,
    metadata JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Add session-aware columns to memories if not exist (idempotent for v0.1 -> v0.2)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'memories' AND column_name = 'source_session_id') THEN
        ALTER TABLE memories ADD COLUMN source_session_id INTEGER REFERENCES sessions(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'memories' AND column_name = 'version') THEN
        ALTER TABLE memories ADD COLUMN version INTEGER DEFAULT 1;
    END IF;
END $$;

CREATE INDEX idx_memories_type ON memories(memory_type);
CREATE INDEX idx_memories_scope ON memories(scope);
CREATE INDEX idx_memories_source_task ON memories(source_task_id);
CREATE INDEX idx_memories_source_session ON memories(source_session_id);
CREATE INDEX idx_memories_active ON memories(is_active);

-- ============================================
-- Skills
-- ============================================
CREATE TABLE IF NOT EXISTS skills (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    owner VARCHAR(100) DEFAULT 'system',
    category VARCHAR(100) DEFAULT 'general',
    current_version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_skills_name ON skills(name);
CREATE INDEX idx_skills_category ON skills(category);

-- ============================================
-- Skill Versions
-- ============================================
CREATE TABLE IF NOT EXISTS skill_versions (
    id SERIAL PRIMARY KEY,
    skill_id INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    content JSONB NOT NULL DEFAULT '{}',
    changelog TEXT,
    created_by INTEGER REFERENCES users(id),
    parent_version_id INTEGER REFERENCES skill_versions(id),
    is_active BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(skill_id, version_number)
);

CREATE INDEX idx_skill_versions_skill_id ON skill_versions(skill_id);
CREATE INDEX idx_skill_versions_active ON skill_versions(is_active);

-- ============================================
-- SOPs (Standard Operating Procedures)
-- ============================================
CREATE TABLE IF NOT EXISTS sops (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    owner VARCHAR(100) DEFAULT 'system',
    category VARCHAR(100) DEFAULT 'general',
    current_version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sop_versions (
    id SERIAL PRIMARY KEY,
    sop_id INTEGER NOT NULL REFERENCES sops(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    content JSONB NOT NULL DEFAULT '{}',
    changelog TEXT,
    created_by INTEGER REFERENCES users(id),
    parent_version_id INTEGER REFERENCES sop_versions(id),
    is_active BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(sop_id, version_number)
);

-- ============================================
-- Workflows
-- ============================================
CREATE TABLE IF NOT EXISTS workflows (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    owner VARCHAR(100) DEFAULT 'system',
    category VARCHAR(100) DEFAULT 'general',
    current_version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS workflow_versions (
    id SERIAL PRIMARY KEY,
    workflow_id INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    content JSONB NOT NULL DEFAULT '{}',
    changelog TEXT,
    created_by INTEGER REFERENCES users(id),
    parent_version_id INTEGER REFERENCES workflow_versions(id),
    is_active BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(workflow_id, version_number)
);

-- ============================================
-- Subagents
-- ============================================
CREATE TABLE IF NOT EXISTS subagents (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    role VARCHAR(100) NOT NULL,
    -- product, operation, dev, data, security
    context JSONB DEFAULT '{}',
    permissions JSONB DEFAULT '{}',
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, running, completed, failed
    result JSONB DEFAULT '{}',
    parent_subagent_id INTEGER REFERENCES subagents(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX idx_subagents_task_id ON subagents(task_id);

-- ============================================
-- MCP Servers
-- ============================================
CREATE TABLE IF NOT EXISTS mcp_servers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    server_type VARCHAR(100) NOT NULL,
    -- sse, stdio, http
    endpoint TEXT,
    command TEXT,
    args JSONB DEFAULT '[]',
    env JSONB DEFAULT '{}',
    capabilities JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    auth_config JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- Eval Runs
-- ============================================
CREATE TABLE IF NOT EXISTS eval_runs (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    eval_type VARCHAR(100) NOT NULL,
    -- task_quality, skill_improvement, tool_success_rate, memory_relevance
    score DECIMAL(4,2),
    metrics JSONB DEFAULT '{}',
    feedback TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- Artifacts
-- ============================================
CREATE TABLE IF NOT EXISTS artifacts (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    subagent_id INTEGER,
    artifact_type VARCHAR(100) NOT NULL,
    name VARCHAR(500) NOT NULL,
    storage_path TEXT,
    content TEXT,
    mime_type VARCHAR(100),
    size_bytes INTEGER,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_artifacts_task_id ON artifacts(task_id);

-- ============================================
-- Pitfall Library (避坑库)
-- ============================================
CREATE TABLE IF NOT EXISTS pitfall_library (
    id SERIAL PRIMARY KEY,
    source_task_id INTEGER REFERENCES tasks(id),
    source_event_id INTEGER REFERENCES task_events(id),
    category VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    solution TEXT,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- Seed Data
-- ============================================
-- Default admin user. Password is 'admin123' (bcrypt hashed). Change immediately after first login.
INSERT INTO users (email, password, name, role, permissions)
VALUES ('admin@enterprise.local', '$2b$10$pD9s7N0daI0rhTjreRGnpez5v26LstbfnPj6Ic0JbqAIqTXzHCING', 'System Admin', 'admin', '{"all": true}')
ON CONFLICT (email) DO NOTHING;

-- 默认 Skill: 竞品调研报告生成
INSERT INTO skills (name, description, owner, category, current_version, metadata)
VALUES (
    'competitor_research_report',
    '利用指定 Skills 生成竞品调研报告，并写入指定 Lark 文档',
    'product',
    'research',
    1,
    '{"applicable_scenarios":["竞品调研","市场分析"],"input_schema":{"target_competitors":"array","dimensions":"array"},"output_schema":{"report_url":"string","summary":"string"},"estimated_duration_minutes":30,"risk_level":"low"}'
)
ON CONFLICT (name) DO NOTHING;

INSERT INTO skill_versions (skill_id, version_number, content, changelog, is_active)
VALUES (
    (SELECT id FROM skills WHERE name = 'competitor_research_report'),
    1,
    '{"steps":["1. 收集竞品基本信息","2. 分析产品功能对比","3. 总结优劣势","4. 生成报告并输出"],"recommended_tools":["lark.create_doc","web.search"],"risk_hints":["确保数据来源可靠"],"rollback":"删除已创建的文档","examples":[],"eval_metrics":["报告完整性","数据准确性"]}',
    'Initial version',
    TRUE
)
ON CONFLICT DO NOTHING;

-- 默认 Skill: Bug 修复工作流
INSERT INTO skills (name, description, owner, category, current_version, metadata)
VALUES (
    'bug_fix_workflow',
    '回忆测试用例中的 bug，读取最新模块 SOP，修改 bug，并生成 HTML 演示文件',
    'engineering',
    'development',
    1,
    '{"applicable_scenarios":["bug 修复","测试反馈处理"],"input_schema":{"bug_description":"string","module":"string"},"output_schema":{"fix_commit":"string","demo_file":"string"},"estimated_duration_minutes":60,"risk_level":"medium"}'
)
ON CONFLICT (name) DO NOTHING;

INSERT INTO skill_versions (skill_id, version_number, content, changelog, is_active)
VALUES (
    (SELECT id FROM skills WHERE name = 'bug_fix_workflow'),
    1,
    '{"steps":["1. 检索历史 bug 记录和记忆","2. 读取对应模块 SOP","3. 分析并定位 bug 根因","4. 实施修复","5. 生成 HTML 演示文件验证"],"recommended_tools":["github.read_issue","github.create_pr","file.write"],"risk_hints":["修改前确认分支","生产环境需审批"],"rollback":"revert commit","examples":[],"eval_metrics":["修复成功率","回归测试通过率"]}',
    'Initial version',
    TRUE
)
ON CONFLICT DO NOTHING;

-- 默认 SOP: 代码审查
INSERT INTO sops (name, description, owner, category, current_version, metadata)
VALUES (
    'code_review_sop',
    '代码审查标准操作流程',
    'engineering',
    'development',
    1,
    '{"applicable_scenarios":["PR/MR 审查","代码质量检查"],"risk_level":"low"}'
)
ON CONFLICT (name) DO NOTHING;

INSERT INTO sop_versions (sop_id, version_number, content, changelog, is_active)
VALUES (
    (SELECT id FROM sops WHERE name = 'code_review_sop'),
    1,
    '{"steps":["1. 检查代码风格和规范","2. 检查逻辑正确性","3. 检查测试覆盖率","4. 检查安全漏洞","5. 提供改进建议"],"checklist":["命名规范","注释完整","边界条件处理","异常处理","性能影响"],"rollback":"追加修正说明"}',
    'Initial version',
    TRUE
)
ON CONFLICT DO NOTHING;
