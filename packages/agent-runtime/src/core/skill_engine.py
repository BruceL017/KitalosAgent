from __future__ import annotations
import json
from typing import Any
from sqlalchemy import text

from src.db.database import async_session
from src.core.provider_router import ProviderRouter


class SkillEngine:
    def __init__(self, provider_router: ProviderRouter):
        self.router = provider_router

    async def get_active_skills(self, category: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        async with async_session() as session:
            sql = """
                SELECT s.id, s.name, s.description, s.category, s.current_version, sv.content, sv.version_number
                FROM skills s
                JOIN skill_versions sv ON sv.skill_id = s.id AND sv.is_active = TRUE
                WHERE s.is_active = TRUE
            """
            params: dict[str, Any] = {}
            if category:
                sql += " AND s.category = :category"
                params["category"] = category
            sql += " LIMIT :limit"
            params["limit"] = limit
            result = await session.execute(text(sql), params)
            return [dict(r) for r in result.mappings().all()]

    async def get_skill_by_name(self, name: str) -> dict[str, Any] | None:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    SELECT s.id, s.name, s.description, s.category, s.current_version, sv.content, sv.version_number
                    FROM skills s
                    JOIN skill_versions sv ON sv.skill_id = s.id AND sv.is_active = TRUE
                    WHERE s.name = :name AND s.is_active = TRUE
                """),
                {"name": name}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def auto_evolve(self, task_id: int, task_title: str, events: list[dict[str, Any]], existing_skills: list[dict[str, Any]], eval_score: float | None = None) -> dict[str, Any]:
        """任务结束后自动生成 Skill 更新提案"""
        if not existing_skills:
            return {"status": "no_skills_to_update"}

        # Eval gate: if eval_score < 0.6, do not auto-publish
        if eval_score is not None and eval_score < 0.6:
            return {
                "status": "proposal",
                "reason": f"eval_score {eval_score} below threshold 0.6",
                "skill_id": existing_skills[0]["id"],
                "skill_name": existing_skills[0]["name"],
            }

        # 构建 LLM prompt 来生成改进建议
        skill = existing_skills[0]
        prompt = f"""基于以下任务执行经验，请为 Skill "{skill['name']}" 生成改进建议。

任务: {task_title}
事件摘要:
"""
        for ev in events[:10]:
            prompt += f"- {ev['event_type']}: {json.dumps(ev.get('payload', {}), ensure_ascii=False)[:200]}\n"

        prompt += f"""
当前 Skill 内容:
{json.dumps(skill.get('content', {}), ensure_ascii=False, indent=2)}

请输出 JSON 格式:
{{
  "proposed_changes": "改进描述",
  "updated_steps": ["步骤1", "步骤2"],
  "new_tools": ["tool1"],
  "risk_updates": ["风险提示"],
  "confidence": 0.85
}}
"""

        response = await self.router.chat([
            {"role": "system", "content": "你是一个企业级 Agent 的 Skill 优化专家。请基于执行经验改进 Skill。"},
            {"role": "user", "content": prompt}
        ], temperature=0.3)

        content = response.get("content", "")
        # 尝试解析 JSON
        try:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                proposal = json.loads(json_match.group())
            else:
                proposal = {"proposed_changes": content, "confidence": 0.5}
        except Exception:
            proposal = {"proposed_changes": content, "confidence": 0.5}

        # 如果置信度足够高，自动创建新版本
        confidence = proposal.get("confidence", 0)
        new_version_id = None
        if confidence >= 0.7:
            new_version_id = await self._create_new_version(skill["id"], skill["current_version"], proposal, task_id)

        return {
            "skill_id": skill["id"],
            "skill_name": skill["name"],
            "proposal": proposal,
            "confidence": confidence,
            "new_version_id": new_version_id,
            "status": "auto_published" if new_version_id else "proposed",
        }

    async def _create_new_version(self, skill_id: int, current_version: int, proposal: dict[str, Any], task_id: int) -> int | None:
        async with async_session() as session:
            # 获取当前版本内容
            result = await session.execute(
                text("SELECT content FROM skill_versions WHERE skill_id = :skill_id AND is_active = TRUE"),
                {"skill_id": skill_id}
            )
            row = result.mappings().first()
            if not row:
                return None
            old_content = dict(row)["content"]
            if isinstance(old_content, str):
                old_content = json.loads(old_content)

            # 合并改进
            new_content = dict(old_content)
            if "updated_steps" in proposal:
                new_content["steps"] = proposal["updated_steps"]
            if "new_tools" in proposal:
                current_tools = set(new_content.get("recommended_tools", []))
                current_tools.update(proposal["new_tools"])
                new_content["recommended_tools"] = list(current_tools)
            if "risk_updates" in proposal:
                current_risks = set(new_content.get("risk_hints", []))
                current_risks.update(proposal["risk_updates"])
                new_content["risk_hints"] = list(current_risks)

            new_version = current_version + 1

            # 将旧版本设为 inactive
            await session.execute(
                text("UPDATE skill_versions SET is_active = FALSE WHERE skill_id = :skill_id"),
                {"skill_id": skill_id}
            )

            # 插入新版本
            result = await session.execute(
                text("""
                    INSERT INTO skill_versions (skill_id, version_number, content, changelog, is_active, created_at)
                    VALUES (:skill_id, :version_number, :content, :changelog, TRUE, NOW())
                    RETURNING id
                """),
                {
                    "skill_id": skill_id,
                    "version_number": new_version,
                    "content": json.dumps(new_content),
                    "changelog": f"Auto-evolved from task #{task_id}: {proposal.get('proposed_changes', '')[:200]}",
                }
            )

            # 更新 skills 表
            await session.execute(
                text("UPDATE skills SET current_version = :version, updated_at = NOW() WHERE id = :id"),
                {"version": new_version, "id": skill_id}
            )

            await session.commit()
            return result.scalar_one()

    async def get_version_diff(self, skill_id: int, version_a: int, version_b: int) -> dict[str, Any]:
        """查询两个版本的内容，返回 diff 摘要"""
        async with async_session() as session:
            result = await session.execute(
                text("SELECT version_number, content FROM skill_versions WHERE skill_id = :skill_id AND version_number IN (:va, :vb)"),
                {"skill_id": skill_id, "va": version_a, "vb": version_b}
            )
            rows = result.mappings().all()
            if len(rows) < 2:
                return {"error": "One or both versions not found", "skill_id": skill_id, "version_a": version_a, "version_b": version_b}

            versions = {}
            for r in rows:
                content = dict(r)["content"]
                if isinstance(content, str):
                    import json
                    try:
                        content = json.loads(content)
                    except Exception:
                        content = {}
                versions[dict(r)["version_number"]] = content

            a_content = versions.get(version_a, {})
            b_content = versions.get(version_b, {})

            changed_fields = []
            all_keys = set(a_content.keys()) | set(b_content.keys())
            for key in all_keys:
                if a_content.get(key) != b_content.get(key):
                    changed_fields.append(key)

            return {
                "skill_id": skill_id,
                "version_a": version_a,
                "version_b": version_b,
                "changed_fields": changed_fields,
                "has_changes": bool(changed_fields),
                "summary": f"Changed fields: {', '.join(changed_fields) if changed_fields else 'none'}",
            }

    async def rollback_skill(self, skill_id: int, target_version: int) -> bool:
        """回滚 Skill 到指定版本"""
        async with async_session() as session:
            await session.execute(
                text("UPDATE skill_versions SET is_active = FALSE WHERE skill_id = :skill_id"),
                {"skill_id": skill_id}
            )
            await session.execute(
                text("UPDATE skill_versions SET is_active = TRUE WHERE skill_id = :skill_id AND version_number = :version"),
                {"skill_id": skill_id, "version": target_version}
            )
            await session.execute(
                text("UPDATE skills SET current_version = :version, updated_at = NOW() WHERE id = :id"),
                {"version": target_version, "id": skill_id}
            )
            await session.commit()
            return True
