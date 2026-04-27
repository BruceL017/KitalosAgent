from __future__ import annotations
import asyncio
import json
from typing import Any
from sqlalchemy import text

from src.db.database import async_session
from src.core.provider_router import ProviderRouter
from src.core.event_logger import EventLogger
from src.core.models import EventType


class SubagentManager:
    def __init__(self, provider_router: ProviderRouter):
        self.router = provider_router

    async def create_subagents(self, task_id: int, roles: list[str], context: dict[str, Any]) -> list[dict[str, Any]]:
        """为任务创建多个 subagent"""
        subagents = []
        for role in roles:
            async with async_session() as session:
                result = await session.execute(
                    text("""
                        INSERT INTO subagents (task_id, name, role, context, status, created_at)
                        VALUES (:task_id, :name, :role, :context, 'pending', NOW())
                        RETURNING id
                    """),
                    {
                        "task_id": task_id,
                        "name": f"{role}_agent_{task_id}",
                        "role": role,
                        "context": json.dumps(context),
                    }
                )
                await session.commit()
                subagent_id = result.scalar_one()
                subagents.append({"id": subagent_id, "role": role, "status": "pending"})
        return subagents

    async def run_subagent(self, subagent_id: int, task_description: str, parent_logger: EventLogger) -> dict[str, Any]:
        """执行单个 subagent"""
        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM subagents WHERE id = :id"), {"id": subagent_id}
            )
            row = result.mappings().first()
            if not row:
                return {"error": "Subagent not found"}
            subagent = dict(row)

        # 更新状态为 running
        await self._update_subagent_status(subagent_id, "running")

        role_prompts = {
            "product": "你是一位资深产品经理。请从产品视角分析问题，关注用户需求、竞品差异、产品价值。",
            "operation": "你是一位运营专家。请从运营视角分析问题，关注增长策略、用户留存、转化漏斗。",
            "dev": "你是一位资深工程师。请从技术视角分析问题，关注架构设计、代码质量、技术债务。",
            "data": "你是一位数据分析师。请从数据视角分析问题，关注指标定义、数据质量、统计显著性。",
            "security": "你是一位安全审计专家。请从安全视角分析问题，关注合规性、漏洞风险、数据保护。",
        }

        system_prompt = role_prompts.get(subagent["role"], "你是一位专业顾问。请基于给定信息提供深入分析。")

        try:
            response = await self.router.chat([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": task_description}
            ], temperature=0.7)

            result_content = response.get("content", "")

            await self._update_subagent_status(subagent_id, "completed", result={"content": result_content})

            await parent_logger.log(EventType.TASK_COMPLETED, {
                "subagent_id": subagent_id,
                "role": subagent["role"],
                "result_preview": result_content[:500],
            })

            return {
                "subagent_id": subagent_id,
                "role": subagent["role"],
                "content": result_content,
                "status": "completed",
            }
        except Exception as e:
            await self._update_subagent_status(subagent_id, "failed", result={"error": str(e)})
            return {"subagent_id": subagent_id, "role": subagent["role"], "error": str(e), "status": "failed"}

    async def run_parallel(self, task_id: int, task_description: str, roles: list[str], context: dict[str, Any], parent_logger: EventLogger) -> dict[str, Any]:
        """并行运行多个 subagent，然后汇总结果"""
        subagents = await self.create_subagents(task_id, roles, context)

        # 并行执行
        results = await asyncio.gather(*[
            self.run_subagent(s["id"], task_description, parent_logger)
            for s in subagents
        ])

        # 主 Agent 汇总
        valid_results = [r for r in results if r.get("status") == "completed"]
        if not valid_results:
            return {"status": "all_failed", "results": results}

        # 使用 LLM 汇总
        summary_prompt = "请汇总以下多个视角的分析结果，识别共识和冲突，给出综合结论：\n\n"
        for r in valid_results:
            summary_prompt += f"【{r['role']}视角】\n{r['content']}\n\n"

        summary_response = await self.router.chat([
            {"role": "system", "content": "你是一位高级战略顾问，擅长整合多视角意见并给出清晰结论。"},
            {"role": "user", "content": summary_prompt}
        ], temperature=0.5)

        return {
            "status": "completed",
            "subagent_results": results,
            "summary": summary_response.get("content", ""),
        }

    async def _update_subagent_status(self, subagent_id: int, status: str, result: dict[str, Any] | None = None):
        async with async_session() as session:
            if result is not None:
                await session.execute(
                    text("UPDATE subagents SET status = :status, result = :result WHERE id = :id"),
                    {"status": status, "result": json.dumps(result), "id": subagent_id}
                )
            else:
                await session.execute(
                    text("UPDATE subagents SET status = :status WHERE id = :id"),
                    {"status": status, "id": subagent_id}
                )
            await session.commit()
