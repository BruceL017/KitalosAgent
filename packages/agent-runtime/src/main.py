import os
import asyncio
import logging
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.services.task_worker import TaskWorker
from src.db.database import init_db, async_session
from src.core.rollback_engine import RollbackEngine
from src.core.event_logger import EventLogger
from src.core.secret_manager import secret_manager
from sqlalchemy import text

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
)
logger = logging.getLogger("agent_runtime")

task_worker = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global task_worker
    await init_db()
    task_worker = TaskWorker()
    asyncio.create_task(task_worker.run())
    logger.info("Agent Runtime started")
    yield
    if task_worker:
        await task_worker.stop()
    logger.info("Agent Runtime stopped")

app = FastAPI(title="Enterprise Agent Runtime", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/metrics")
async def metrics():
    # Reserved for Prometheus metrics
    return {"status": "reserved", "note": "Connect Prometheus here for production metrics"}


@app.get("/health")
async def health():
    global task_worker
    checks = {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
        "version": "0.3.0",
    }
    # DB check
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
            checks["db"] = {"status": "ok"}
    except Exception as e:
        checks["db"] = {"status": "error", "error": str(e)}
        checks["status"] = "degraded"

    # Provider status
    provider_status = task_worker.router.get_status() if task_worker else []
    provider_health = await task_worker.router.health_check() if task_worker else []
    checks["providers"] = provider_status
    checks["provider_health"] = provider_health
    checks["secret_manager"] = {"enabled": secret_manager.enabled}

    # Queue status
    if task_worker:
        checks["queue"] = {
            "running": task_worker._running,
        }
    else:
        checks["queue"] = {"running": False}
        checks["status"] = "degraded"

    return checks

@app.post("/api/tasks/{task_id}/execute")
async def execute_task(task_id: int):
    if task_worker is None:
        return {"error": "Worker not ready"}
    await task_worker.enqueue(task_id)
    logger.info(f"Task {task_id} queued for execution")
    return {"task_id": task_id, "status": "queued"}

@app.post("/api/tasks/{task_id}/pause")
async def pause_task(task_id: int):
    if task_worker is None:
        return {"error": "Worker not ready"}
    await task_worker.pause(task_id)
    logger.info(f"Task {task_id} paused")
    return {"task_id": task_id, "status": "paused"}

@app.post("/api/tasks/{task_id}/resume")
async def resume_task(task_id: int):
    if task_worker is None:
        return {"error": "Worker not ready"}
    await task_worker.resume(task_id)
    logger.info(f"Task {task_id} resumed")
    return {"task_id": task_id, "status": "resumed"}

@app.post("/api/tasks/{task_id}/cancel")
async def cancel_task(task_id: int):
    if task_worker is None:
        return {"error": "Worker not ready"}
    await task_worker.cancel(task_id)
    logger.info(f"Task {task_id} cancelled")
    return {"task_id": task_id, "status": "cancelled"}

@app.get("/api/tasks/{task_id}/status")
async def task_status(task_id: int):
    async with async_session() as session:
        result = await session.execute(text("SELECT * FROM tasks WHERE id = :id"), {"id": task_id})
        row = result.mappings().first()
        if not row:
            return {"error": "Task not found"}
        return dict(row)


@app.post("/api/rollback/{plan_id}/execute")
async def execute_rollback_plan(plan_id: int):
    """Execute a rollback plan via RollbackEngine and record event log."""
    async with async_session() as session:
        result = await session.execute(text("SELECT task_id FROM rollback_plans WHERE id = :id"), {"id": plan_id})
        row = result.mappings().first()
        task_id = row["task_id"] if row else 0
    engine = RollbackEngine()
    ev_logger = EventLogger(task_id=task_id)
    result = await engine.execute_rollback(plan_id, logger=ev_logger)
    logger.info(f"Rollback plan {plan_id} executed for task {task_id}: success={result.get('success')}")
    return {"rollback_plan_id": plan_id, **result}


@app.post("/api/rollback/{plan_id}/dry-run")
async def dry_run_rollback_plan(plan_id: int):
    """Dry-run a rollback plan: describe what would be done without executing."""
    async with async_session() as session:
        result = await session.execute(text("SELECT * FROM rollback_plans WHERE id = :id"), {"id": plan_id})
        row = result.mappings().first()
        if not row:
            return {"error": "Rollback plan not found"}
        plan = dict(row)
        strategy = plan.get("strategy", "unknown")
        payload = plan.get("plan_payload", {})
        if isinstance(payload, str):
            import json
            try:
                payload = json.loads(payload)
            except Exception:
                payload = {}
        return {
            "rollback_plan_id": plan_id,
            "task_id": plan.get("task_id"),
            "strategy": strategy,
            "dry_run": True,
            "estimated_steps": [
                f"Strategy: {strategy}",
                f"Review payload: {json.dumps(payload)[:500]}",
                "No actual changes will be made in dry-run mode"
            ],
        }
