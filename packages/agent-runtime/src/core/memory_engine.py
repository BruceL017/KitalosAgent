from __future__ import annotations
import json
import os
from typing import Any
from datetime import datetime
from sqlalchemy import text

from src.db.database import async_session
from src.core.provider_router import ProviderRouter


class MemoryEngine:
    def __init__(self, provider_router: ProviderRouter):
        self.router = provider_router

    async def retrieve(self, query: str, memory_types: list[str] | None = None, scope: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """检索相关记忆：先用向量相似度，再用关键词匹配兜底"""
        memory_types = memory_types or ["semantic", "procedural"]
        
        # 尝试向量检索（如果 provider 支持 embedding）
        embeddings = await self.router.embed([query])
        if embeddings and embeddings[0]:
            # 使用 pgvector 相似度搜索
            embedding_str = "[" + ",".join(str(v) for v in embeddings[0]) + "]"
            async with async_session() as session:
                if scope:
                    result = await session.execute(
                        text("""
                            SELECT id, memory_type, content, scope, confidence, metadata, created_at,
                                   embedding <-> (:emb)::vector AS distance
                            FROM memories
                            WHERE memory_type = ANY(:types)
                              AND is_active = TRUE
                              AND scope = :scope
                              AND embedding IS NOT NULL
                            ORDER BY embedding <-> (:emb)::vector
                            LIMIT :limit
                        """),
                        {"emb": embedding_str, "types": memory_types, "scope": scope, "limit": limit}
                    )
                else:
                    result = await session.execute(
                        text("""
                            SELECT id, memory_type, content, scope, confidence, metadata, created_at,
                                   embedding <-> (:emb)::vector AS distance
                            FROM memories
                            WHERE memory_type = ANY(:types)
                              AND is_active = TRUE
                              AND embedding IS NOT NULL
                            ORDER BY embedding <-> (:emb)::vector
                            LIMIT :limit
                        """),
                        {"emb": embedding_str, "types": memory_types, "limit": limit}
                    )
                rows = result.mappings().all()
                if rows:
                    memories = []
                    for r in rows:
                        d = dict(r)
                        d.pop("embedding", None)
                        memories.append(d)
                    await self._mark_used([m["id"] for m in memories])
                    return memories

        # Fallback: 关键词 + 时间排序
        async with async_session() as session:
            if scope:
                result = await session.execute(
                    text("""
                        SELECT id, memory_type, content, scope, confidence, metadata, created_at
                        FROM memories
                        WHERE memory_type = ANY(:types)
                          AND is_active = TRUE
                          AND scope = :scope
                          AND content ILIKE :query
                        ORDER BY last_used_at DESC NULLS LAST, created_at DESC
                        LIMIT :limit
                    """),
                    {"types": memory_types, "scope": scope, "query": f"%{query}%", "limit": limit}
                )
            else:
                result = await session.execute(
                    text("""
                        SELECT id, memory_type, content, scope, confidence, metadata, created_at
                        FROM memories
                        WHERE memory_type = ANY(:types)
                          AND is_active = TRUE
                          AND content ILIKE :query
                        ORDER BY last_used_at DESC NULLS LAST, created_at DESC
                        LIMIT :limit
                    """),
                    {"types": memory_types, "query": f"%{query}%", "limit": limit}
                )
            rows = result.mappings().all()
            memories = [dict(r) for r in rows]
            if memories:
                await self._mark_used([m["id"] for m in memories])
            return memories

    async def store(self, memory_type: str, content: str, source_task_id: int | None = None, source_event_id: int | None = None, source_session_id: int | None = None, scope: str = "global", confidence: float = 1.0, metadata: dict[str, Any] | None = None, version: int = 1) -> int | dict[str, Any]:
        """存储新记忆，自动计算 embedding"""
        if confidence < 0.3:
            return {"error": "Confidence too low", "rejected": True}
        if not content or len(content) < 10:
            return {"error": "Content too short", "rejected": True}

        embedding = None
        try:
            embeddings = await self.router.embed([content])
            if embeddings and embeddings[0]:
                embedding = "[" + ",".join(str(v) for v in embeddings[0]) + "]"
        except Exception as e:
            print(f"Embedding failed: {e}")

        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO memories (memory_type, content, embedding, source_task_id, source_event_id, source_session_id, scope, confidence, metadata, version, created_at, updated_at)
                    VALUES (:memory_type, :content, :embedding, :source_task_id, :source_event_id, :source_session_id, :scope, :confidence, :metadata, :version, NOW(), NOW())
                    RETURNING id
                """),
                {
                    "memory_type": memory_type,
                    "content": content,
                    "embedding": embedding,
                    "source_task_id": source_task_id,
                    "source_event_id": source_event_id,
                    "source_session_id": source_session_id,
                    "scope": scope,
                    "confidence": confidence,
                    "metadata": json.dumps(metadata or {}),
                    "version": version,
                }
            )
            await session.commit()
            return result.scalar_one()

    async def _mark_used(self, memory_ids: list[int]):
        if not memory_ids:
            return
        async with async_session() as session:
            await session.execute(
                text("UPDATE memories SET last_used_at = NOW() WHERE id = ANY(:ids)"),
                {"ids": memory_ids}
            )
            await session.commit()

    async def update_after_task(self, task_id: int, task_title: str, tool_results: list[dict[str, Any]], eval_score: float | None = None, session_id: int | None = None) -> dict[str, Any]:
        """任务结束后自动生成 4 类记忆更新，支持 session scope"""
        results = {"episodic": None, "semantic": None, "procedural": None, "performance": None}

        # Determine scope prefix
        session_scope = f"session:{session_id}" if session_id else "global"

        # If eval_score < 0.5, cap confidence for all new memories
        confidence_cap = 0.5 if (eval_score is not None and eval_score < 0.5) else 1.0

        # Episodic: 任务执行轨迹 (session-scoped)
        tool_names = [r.get('tool', r.get('type', 'unknown')) for r in tool_results]
        episodic_content = f"Task #{task_id}: {task_title}. Tools used: {tool_names}. Status: completed."
        results["episodic"] = await self.store(
            "episodic", episodic_content,
            source_task_id=task_id, source_session_id=session_id,
            scope=session_scope, confidence=min(0.95, confidence_cap)
        )

        # Performance: 工具成功率和耗时 (global)
        performance_content = json.dumps({
            "task_id": task_id,
            "tools": [{"tool": r.get("tool", r.get("type", "unknown")), "success": r.get("status") != "failed", "time_ms": r.get("execution_time_ms", 0)} for r in tool_results],
            "eval_score": eval_score,
        }, ensure_ascii=False)
        results["performance"] = await self.store(
            "performance", performance_content,
            source_task_id=task_id, source_session_id=session_id,
            scope="global", confidence=min(0.9, confidence_cap), metadata={"task_id": task_id}
        )

        # Semantic: 提取业务事实（URL、文档、产物等）
        facts = []
        for r in tool_results:
            out = r.get("result", {})
            for k, v in out.items():
                if isinstance(v, str) and (v.startswith("http") or v.startswith("https")):
                    facts.append(f"{r['tool']} produced {k}: {v}")
        if facts:
            semantic_content = "; ".join(facts)
            results["semantic"] = await self.store(
                "semantic", semantic_content,
                source_task_id=task_id, source_session_id=session_id,
                scope=session_scope, confidence=min(0.85, confidence_cap)
            )

        # Procedural: 工具使用经验（每次任务都积累）
        procedural_hints = []
        for r in tool_results:
            if r.get("status") == "failed":
                procedural_hints.append(f"Tool {r.get('tool')} failed: {r.get('error')}. Avoid similar inputs.")
            else:
                procedural_hints.append(f"Tool {r.get('tool')} succeeded with params: {r.get('tool', 'unknown')}")
        if procedural_hints:
            procedural_content = "\n".join(procedural_hints)
            results["procedural"] = await self.store(
                "procedural", procedural_content,
                source_task_id=task_id, source_session_id=session_id,
                scope="global", confidence=min(0.8, confidence_cap), metadata={"task_id": task_id}
            )

        return results
