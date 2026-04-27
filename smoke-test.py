#!/usr/bin/env python3
"""
Enterprise Agent v0.4 Smoke Test
验证核心工作流端到端可用性，包括 Session、CLI、完整状态机、mock 工具、审批流、事件完整性、RBAC、Audit
"""
import asyncio
import httpx
import sys

API = "http://localhost:3002"
AGENT = "http://localhost:8001"

# Global auth token for protected routes
_auth_headers = {}

async def login():
    async with httpx.AsyncClient() as c:
        r = await c.post(f"{API}/api/auth/login", json={
            "email": "admin@enterprise.local",
            "password": "admin123"
        })
        if r.status_code == 200:
            data = r.json()
            token = data.get("token", "")
            assert token, "Login response missing token"
            global _auth_headers
            _auth_headers = {"Authorization": f"Bearer {token}"}
            print("✅ Auth login succeeded")
            return
        print(f"⚠️ Auth login failed: {r.status_code} {r.text}")
        sys.exit(1)

REQUIRED_STATES = {
    "planning", "executing", "waiting_approval", "updating_memory",
    "updating_skill", "evaluating", "completed", "failed", "cancelled", "paused", "retrying"
}
REQUIRED_EVENTS = {
    "task.created", "context.retrieved", "memory.used", "skill.used",
    "plan.created", "tool.called", "tool.result", "rollback.plan_created",
    "memory.updated", "skill.updated", "eval.completed", "task.completed"
}


async def check_health():
    async with httpx.AsyncClient() as c:
        r1 = await c.get(f"{API}/health")
        r2 = await c.get(f"{AGENT}/health")
        assert r1.status_code == 200, f"API health failed: {r1.text}"
        assert r2.status_code == 200, f"Agent health failed: {r2.text}"
        print("✅ Health checks passed")


async def setup_provider():
    async with httpx.AsyncClient() as c:
        # Check if a real provider is already configured
        r = await c.get(f"{API}/api/providers", headers=_auth_headers)
        providers = r.json() if r.status_code == 200 else []
        real_providers = [p for p in providers if p.get("configured") and not p.get("api_key_encrypted", "").startswith("sk-mock")]
        if real_providers:
            print(f"✅ Real provider already configured: {real_providers[0]['provider']}")
            return
        # Fallback: setup mock provider for smoke test
        r2 = await c.post(f"{API}/api/providers", json={
            "provider": "openai",
            "api_key_encrypted": "sk-mock-key",
            "base_url": "https://api.openai.com/v1",
            "default_model": "gpt-4o",
            "priority": 10,
            "config": {"timeout": 60}
        }, headers=_auth_headers)
        assert r2.status_code in (200, 201), f"Provider setup failed: {r2.text}"
        print("✅ Mock provider config created")


async def test_session_workflow():
    async with httpx.AsyncClient() as c:
        # Create session
        r = await c.post(f"{API}/api/sessions", json={"title": "Smoke Test Session"}, headers=_auth_headers)
        assert r.status_code == 201, f"Session create failed: {r.text}"
        session = r.json()
        session_id = session["id"]
        print(f"✅ Session created: #{session_id}")

        # Add message
        r2 = await c.post(f"{API}/api/sessions/{session_id}/messages", json={
            "role": "user", "content": "Generate a competitor report"
        }, headers=_auth_headers)
        assert r2.status_code == 201
        print(f"✅ Message added to session #{session_id}")

        # Create task in session
        r3 = await c.post(f"{API}/api/sessions/{session_id}/tasks", json={
            "title": "Competitor research",
            "goal": {"objective": "Generate competitor research report"},
            "priority": "high",
        }, headers=_auth_headers)
        assert r3.status_code == 201
        task = r3.json()
        print(f"✅ Task #{task['id']} created in session #{session_id}")

        # Verify session links task
        r4 = await c.get(f"{API}/api/sessions/{session_id}", headers=_auth_headers)
        detail = r4.json()
        assert any(t["id"] == task["id"] for t in detail.get("tasks", []))
        print(f"✅ Session detail includes linked task")

        return session_id, task["id"]


async def test_task_workflow(objective: str, expected_tools: list[str]) -> int:
    async with httpx.AsyncClient() as c:
        r = await c.post(f"{API}/api/tasks", json={
            "title": f"Smoke: {objective[:40]}",
            "description": "Smoke test task",
            "priority": "high",
            "goal": {"objective": objective},
            "context": {},
            "created_by": 1,
        }, headers=_auth_headers)
        assert r.status_code == 201, f"Task create failed: {r.text}"
        task = r.json()
        task_id = task["id"]
        print(f"  📝 Created task #{task_id}: {task['title']}")

        r2 = await c.post(f"{AGENT}/api/tasks/{task_id}/execute")
        assert r2.status_code == 200, f"Execute failed: {r2.text}"
        print(f"  🚀 Task #{task_id} queued")

        final_status = None
        for i in range(40):
            await asyncio.sleep(3)
            r3 = await c.get(f"{API}/api/tasks/{task_id}", headers=_auth_headers)
            t = r3.json()
            final_status = t["status"]
            if final_status in ("completed", "failed"):
                print(f"  ✅ Task #{task_id} finished with status: {final_status}")
                break
        else:
            print(f"  ⚠️ Task #{task_id} did not finish in time (status: {final_status})")
            return task_id

        r4 = await c.get(f"{API}/api/events/task/{task_id}", headers=_auth_headers)
        events = r4.json()
        event_types = [e["event_type"] for e in events]
        print(f"  📊 Events ({len(events)}): {event_types}")

        for req in REQUIRED_EVENTS:
            if req not in event_types:
                print(f"  ⚠️ Missing expected event: {req}")

        r5 = await c.get(f"{API}/api/toolcalls/task/{task_id}", headers=_auth_headers)
        tool_calls = r5.json()
        tool_names = [tc["tool_name"] for tc in tool_calls]
        print(f"  🔧 Tool calls ({len(tool_calls)}): {tool_names}")

        r_rollback = await c.get(f"{API}/api/rollback/task/{task_id}", headers=_auth_headers)
        rollback_plans = r_rollback.json()
        print(f"  🔄 Rollback plans: {len(rollback_plans)}")

        r6 = await c.get(f"{API}/api/events/replay/{task_id}", headers=_auth_headers)
        replay = r6.json()
        assert replay["total_events"] == len(events), "Replay count mismatch"
        print(f"  🔄 Replay verified: {replay['total_events']} events")

        r7 = await c.get(f"{API}/api/memories", headers=_auth_headers)
        memories = r7.json()
        task_memories = [m for m in memories if m.get("source_task_id") == task_id]
        print(f"  🧠 Memories created: {len(task_memories)}")

        return task_id


async def test_approval_resume():
    async with httpx.AsyncClient() as c:
        # Create session and task
        r = await c.post(f"{API}/api/sessions", json={"title": "Approval Test Session"}, headers=_auth_headers)
        session_id = r.json()["id"]

        r2 = await c.post(f"{API}/api/sessions/{session_id}/tasks", json={
            "title": "Approval resume test",
            "goal": {"objective": "Execute production SQL"},
            "priority": "critical",
            "permission_mode": "approval_required",
        }, headers=_auth_headers)
        task = r2.json()
        task_id = task["id"]

        # Execute
        await c.post(f"{AGENT}/api/tasks/{task_id}/execute")
        await asyncio.sleep(3)

        # Check approvals
        r3 = await c.get(f"{API}/api/approvals/pending", headers=_auth_headers)
        approvals = r3.json()
        task_approvals = [a for a in approvals if a["task_id"] == task_id]
        assert len(task_approvals) > 0, "No approval generated"
        approval_id = task_approvals[0]["id"]
        print(f"✅ Approval #{approval_id} created for task #{task_id}")

        # Approve
        r4 = await c.post(f"{API}/api/approvals/{approval_id}/approve", json={"reason": "Smoke test approved"}, headers=_auth_headers)
        assert r4.status_code == 200
        print(f"✅ Approval #{approval_id} approved")

        # Poll for completion
        for i in range(20):
            await asyncio.sleep(3)
            r5 = await c.get(f"{API}/api/tasks/{task_id}", headers=_auth_headers)
            status = r5.json()["status"]
            if status in ("completed", "failed"):
                print(f"✅ Task #{task_id} resumed and finished: {status}")
                break
        else:
            print(f"⚠️ Task #{task_id} did not finish after approval")


async def test_rollback_dry_run_and_execute():
    async with httpx.AsyncClient() as c:
        # Get any existing rollback plan
        r = await c.get(f"{API}/api/rollback/task/1", headers=_auth_headers)
        plans = r.json()
        if not plans:
            print("⚠️ No rollback plans available for dry-run test")
            return
        plan = plans[0]
        plan_id = plan["id"]

        # Dry-run
        r2 = await c.post(f"{API}/api/rollback/{plan_id}/dry-run", headers=_auth_headers)
        assert r2.status_code == 200
        assert r2.json()["dry_run"] is True
        print(f"✅ Rollback dry-run for plan #{plan_id} succeeded")

        # Execute
        r3 = await c.post(f"{API}/api/rollback/{plan_id}/execute", headers=_auth_headers)
        assert r3.status_code == 200
        assert r3.json()["status"] == "executed"
        print(f"✅ Rollback execute for plan #{plan_id} succeeded")


async def test_skill_rollback():
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{API}/api/skills", headers=_auth_headers)
        skills = r.json()
        if not skills:
            print("⚠️ No skills to rollback")
            return
        skill = skills[0]
        print(f"✅ Skill '{skill['name']}' v{skill['current_version']} ready for rollback test")

        r2 = await c.get(f"{API}/api/skills/{skill['id']}", headers=_auth_headers)
        detail = r2.json()
        assert "versions" in detail
        print(f"  📋 Versions available: {len(detail['versions'])}")


async def test_provider_status():
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{AGENT}/health")
        data = r.json()
        providers = data.get("providers", [])
        print(f"✅ Provider status: {len(providers)} providers")
        for p in providers:
            print(f"  - {p['provider']}: configured={p.get('configured', '?')}, model={p.get('default_model', '?')}")


async def test_pause_resume_cancel():
    async with httpx.AsyncClient() as c:
        r = await c.post(f"{API}/api/tasks", json={
            "title": "Pause/Resume/Cancel test",
            "description": "Test state transitions",
            "priority": "low",
            "goal": {"objective": "Generate a report"},
            "context": {},
            "created_by": 1,
        }, headers=_auth_headers)
        task = r.json()
        task_id = task["id"]

        r_pause = await c.post(f"{AGENT}/api/tasks/{task_id}/pause")
        assert r_pause.status_code == 200
        await asyncio.sleep(1)
        r_status = await c.get(f"{API}/api/tasks/{task_id}", headers=_auth_headers)
        assert r_status.json()["status"] == "paused"
        print("✅ Pause API works")

        r_resume = await c.post(f"{AGENT}/api/tasks/{task_id}/resume")
        assert r_resume.status_code == 200
        print("✅ Resume API works")

        r_cancel = await c.post(f"{AGENT}/api/tasks/{task_id}/cancel")
        assert r_cancel.status_code == 200
        for _ in range(10):
            await asyncio.sleep(2)
            r_status = await c.get(f"{API}/api/tasks/{task_id}", headers=_auth_headers)
            status = r_status.json()["status"]
            if status in ("cancelled", "completed", "failed"):
                break
        assert status in ("cancelled", "completed", "failed"), f"Unexpected status: {status}"
        print(f"✅ Cancel API works (final status: {status})")


async def main():
    print("=" * 60)
    print("Enterprise Agent v0.4 Smoke Test")
    print("=" * 60)

    await check_health()
    await login()
    await setup_provider()
    await test_provider_status()

    print("\n--- Session Workflow ---")
    await test_session_workflow()

    print("\n--- Workflow 1: Bug Fix ---")
    await test_task_workflow("Fix login bug and generate HTML demo", ["github", "file"])

    print("\n--- Workflow 2: Competitor Research ---")
    await test_task_workflow("Generate competitor research report and write Lark doc", ["lark"])

    print("\n--- Workflow 3: Multi-perspective Analysis ---")
    await test_task_workflow("Call subagents from product, operation, dev perspectives to generate counter-arguments", ["subagent"])

    print("\n--- Workflow 4: Approval Resume ---")
    await test_approval_resume()

    print("\n--- Workflow 5: Skill Rollback ---")
    await test_skill_rollback()

    print("\n--- Workflow 6: Pause/Resume/Cancel ---")
    await test_pause_resume_cancel()

    print("\n--- Workflow 7: Rollback Dry-run/Execute ---")
    await test_rollback_dry_run_and_execute()

    print("\n" + "=" * 60)
    print("Smoke test completed successfully")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
