from __future__ import annotations
import os
import asyncio
import time
import json
import logging
from typing import Any
from abc import ABC, abstractmethod
from datetime import datetime
from collections import deque

from sqlalchemy import text
from src.db.database import async_session
from src.core.secret_manager import secret_manager

logger = logging.getLogger("provider_router")


class ProviderAdapter(ABC):
    name: str

    def __init__(self, api_key: str, base_url: str | None = None, default_model: str | None = None, config: dict[str, Any] | None = None):
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model
        self.config = config or {}
        self.timeout = self.config.get("timeout", 60)
        self.max_retries = self.config.get("max_retries", 3)
        self._configured = bool(api_key) and not (api_key.startswith("mock") or api_key.startswith("sk-mock"))
        self._last_error: str | None = None
        self._usage_stats = {"calls": 0, "tokens_prompt": 0, "tokens_completion": 0, "tokens_total": 0, "errors": 0, "last_call_at": None}
        self._rate_limit_window = self.config.get("rate_limit_window", 60)  # seconds
        self._rate_limit_max = self.config.get("rate_limit_max", 100)  # calls per window
        self._call_history: deque[float] = deque()

    @property
    def configured(self) -> bool:
        return self._configured

    @property
    def health_status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": self.configured,
            "default_model": self.default_model,
            "last_error": self._last_error,
            "usage_stats": self._usage_stats,
        }

    def _check_rate_limit(self) -> bool:
        """Check if provider is within rate limit. Returns True if allowed."""
        now = time.time()
        # Remove calls outside the window
        while self._call_history and self._call_history[0] < now - self._rate_limit_window:
            self._call_history.popleft()
        return len(self._call_history) < self._rate_limit_max

    def _record_call(self, tokens_prompt: int = 0, tokens_completion: int = 0, error: bool = False):
        now = time.time()
        self._call_history.append(now)
        self._usage_stats["calls"] += 1
        self._usage_stats["tokens_prompt"] += tokens_prompt
        self._usage_stats["tokens_completion"] += tokens_completion
        self._usage_stats["tokens_total"] += tokens_prompt + tokens_completion
        if error:
            self._usage_stats["errors"] += 1
        self._usage_stats["last_call_at"] = datetime.utcnow().isoformat()

    @abstractmethod
    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None, model: str | None = None, temperature: float = 0.7) -> dict[str, Any]:
        ...

    @abstractmethod
    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        ...


class MockProviderAdapter(ProviderAdapter):
    """Stable mock provider that never fails. Returns structured mock responses."""
    name = "mock"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        # Extract objective from last user message
        user_content = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                user_content = m.get("content", "")
                break

        # Parse the original goal objective from the prompt (first line after "Goal: ")
        objective = user_content
        for line in user_content.splitlines():
            if line.startswith("Goal:"):
                objective = line.replace("Goal:", "").strip()
                break

        # Generate deterministic mock plan based on objective keywords
        plan = self._generate_mock_plan(objective)

        return {
            "content": f"Mock plan generated for: {objective[:100]}",
            "tool_calls": [],
            "model": model or self.default_model or "mock-model",
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            "mock": True,
            "plan": plan,
        }

    async def embed(self, texts, model=None):
        # Return deterministic mock embeddings (1536-dim zeros with small hash-based variations)
        import hashlib
        results = []
        for t in texts:
            h = hashlib.md5(t.encode()).hexdigest()
            seed = int(h, 16)
            emb = [((seed + i * 31) % 1000) / 10000.0 for i in range(1536)]
            results.append(emb)
        return results

    def _generate_mock_plan(self, objective: str) -> list[dict[str, Any]]:
        obj = objective.lower()
        plan: list[dict[str, Any]] = []

        if "bug" in obj or "fix" in obj:
            plan.append({"type": "tool_call", "tool": "github", "params": {"action": "read_issue", "owner": "example", "repo": "repo"}, "reason": "Read bug details"})
            plan.append({"type": "reasoning", "content": "Analyze root cause of the bug"})
            plan.append({"type": "tool_call", "tool": "github", "params": {"action": "open_pr", "owner": "example", "repo": "repo", "title": "Fix: bug"}, "reason": "Submit fix PR"})
            plan.append({"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/fix_demo.html", "content": "<html><body><h1>Fix Demo</h1></body></html>", "mime_type": "text/html"}, "reason": "Generate demo file"})
        elif "report" in obj or "调研" in obj or "文档" in obj or "competitor" in obj:
            plan.append({"type": "subagent", "roles": ["product", "operation", "dev"], "task": f"Analyze from each perspective: {objective}"})
            plan.append({"type": "tool_call", "tool": "lark", "params": {"action": "write_doc", "title": "Report", "content": f"Report: {objective}"}, "reason": "Create report document"})
        elif "subagent" in obj or "反方" in obj or "多角度" in obj or "perspective" in obj:
            plan.append({"type": "subagent", "roles": ["product", "operation", "dev"], "task": objective})
            plan.append({"type": "reasoning", "content": "Synthesize multi-perspective analysis"})
        elif "sql" in obj or "database" in obj or "supabase" in obj:
            plan.append({"type": "tool_call", "tool": "supabase", "params": {"action": "read_sql", "sql": "SELECT * FROM users LIMIT 10"}, "reason": "Read data"})
        elif "message" in obj or "telegram" in obj or "notify" in obj:
            plan.append({"type": "tool_call", "tool": "telegram", "params": {"action": "send_message", "chat_id": "12345", "text": "Notification"}, "reason": "Send notification"})
        else:
            plan.append({"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/result.txt", "content": f"Result: {objective}", "mime_type": "text/plain"}, "reason": "Default file output"})

        plan.append({"type": "final_answer", "content": f"Task completed: {objective[:100]}"})
        return plan


class OpenAIAdapter(ProviderAdapter):
    name = "openai"

    def __init__(self, api_key: str, base_url: str | None = None, default_model: str | None = None, config: dict[str, Any] | None = None):
        super().__init__(api_key, base_url, default_model, config)
        self.embed_model = self.config.get("embed_model") or os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
            kwargs = {
                "model": model or self.default_model or "gpt-4o",
                "messages": messages,
                "temperature": temperature,
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            response = await client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            usage = {}
            if response.usage:
                try:
                    usage = {
                        "prompt_tokens": getattr(response.usage, "prompt_tokens", 0),
                        "completion_tokens": getattr(response.usage, "completion_tokens", 0),
                        "total_tokens": getattr(response.usage, "total_tokens", 0),
                    }
                except Exception:
                    usage = dict(response.usage) if hasattr(response.usage, "__dict__") else {}
            return {
                "content": msg.content or "",
                "tool_calls": [
                    {"id": tc.id, "type": tc.type, "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in (msg.tool_calls or [])
                ],
                "model": response.model,
                "usage": usage,
            }
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        if not self.configured:
            return []
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
            response = await client.embeddings.create(
                model=model or self.embed_model,
                input=texts
            )
            return [item.embedding for item in response.data]
        except Exception as e:
            self._last_error = str(e)
            return []


class ClaudeAdapter(ProviderAdapter):
    name = "claude"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            import anthropic
            client = anthropic.AsyncAnthropic(api_key=self.api_key, base_url=self.base_url)
            system = None
            conv_messages = []
            for m in messages:
                if m.get("role") == "system":
                    system = m.get("content")
                else:
                    conv_messages.append({"role": m["role"], "content": m["content"]})
            kwargs = {
                "model": model or self.default_model or "claude-3-5-sonnet-20241022",
                "max_tokens": 4096,
                "messages": conv_messages,
                "temperature": temperature,
            }
            if system:
                kwargs["system"] = system
            if tools:
                kwargs["tools"] = tools
            response = await client.messages.create(**kwargs)
            content_text = ""
            tool_calls = []
            for block in response.content:
                if block.type == "text":
                    content_text += block.text
                elif block.type == "tool_use":
                    tool_calls.append({"id": block.id, "type": "function", "function": {"name": block.name, "arguments": str(block.input)}})
            return {
                "content": content_text,
                "tool_calls": tool_calls,
                "model": response.model,
                "usage": {"prompt_tokens": response.usage.input_tokens, "completion_tokens": response.usage.output_tokens, "total_tokens": response.usage.input_tokens + response.usage.output_tokens},
            }
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        return []


class GeminiAdapter(ProviderAdapter):
    name = "gemini"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            m = model or self.default_model or "gemini-1.5-pro"
            convo = []
            for msg in messages:
                if msg.get("role") == "system":
                    continue
                role = "user" if msg["role"] == "user" else "model"
                convo.append({"role": role, "parts": [msg["content"]]})
            model_obj = genai.GenerativeModel(m)
            response = await model_obj.generate_content_async(convo[0]["parts"][0] if convo else "Hello")
            return {"content": response.text or "", "tool_calls": [], "model": m, "usage": {}}
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        if not self.configured:
            return []
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            result = await genai.embed_content_async(model="models/embedding-001", content=texts)
            return result.get("embedding", [])
        except Exception as e:
            self._last_error = str(e)
            return []


class DeepSeekAdapter(ProviderAdapter):
    name = "deepseek"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.api_key, base_url=self.base_url or "https://api.deepseek.com")
            kwargs = {"model": model or self.default_model or "deepseek-chat", "messages": messages, "temperature": temperature}
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            response = await client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            return {
                "content": msg.content or "",
                "tool_calls": [{"id": tc.id, "type": tc.type, "function": {"name": tc.function.name, "arguments": tc.function.arguments}} for tc in (msg.tool_calls or [])],
                "model": response.model,
                "usage": dict(response.usage) if response.usage else {},
            }
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        return []


class ZhipuAdapter(ProviderAdapter):
    name = "zhipu"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            from zhipuai import ZhipuAI
            client = ZhipuAI(api_key=self.api_key)
            kwargs = {"model": model or self.default_model or "glm-4", "messages": messages, "temperature": temperature}
            if tools:
                kwargs["tools"] = tools
            response = client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            return {
                "content": msg.content or "",
                "tool_calls": [{"id": tc.id, "type": tc.type, "function": {"name": tc.function.name, "arguments": tc.function.arguments}} for tc in (msg.tool_calls or [])],
                "model": response.model,
                "usage": dict(response.usage) if response.usage else {},
            }
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        return []


class KimiAdapter(ProviderAdapter):
    name = "kimi"

    async def chat(self, messages, tools=None, model=None, temperature=0.7):
        if not self.configured:
            return {"error": "Mock key configured", "content": "", "tool_calls": []}
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.api_key, base_url=self.base_url or "https://api.moonshot.cn/v1")
            kwargs = {"model": model or self.default_model or "moonshot-v1-8k", "messages": messages, "temperature": temperature}
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            response = await client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            return {
                "content": msg.content or "",
                "tool_calls": [{"id": tc.id, "type": tc.type, "function": {"name": tc.function.name, "arguments": tc.function.arguments}} for tc in (msg.tool_calls or [])],
                "model": response.model,
                "usage": dict(response.usage) if response.usage else {},
            }
        except Exception as e:
            self._last_error = str(e)
            return {"error": str(e), "content": "", "tool_calls": []}

    async def embed(self, texts, model=None):
        return []


class ProviderRouter:
    def __init__(self):
        self._providers: dict[str, ProviderAdapter] = {}
        self._priority_order: list[str] = []
        self._mock_adapter = MockProviderAdapter("mock-key")
        self._fallback_chain: list[str] = []

    async def load_from_db(self):
        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM provider_configs WHERE is_active = TRUE ORDER BY priority DESC")
            )
            rows = result.mappings().all()
            for row in rows:
                provider = self._create_adapter(dict(row))
                if provider:
                    self._providers[row["provider"]] = provider
                    self._priority_order.append(row["provider"])
            self._fallback_chain = list(self._priority_order)

    def _create_adapter(self, config: dict[str, Any]) -> ProviderAdapter | None:
        name = config["provider"]
        key = secret_manager.decrypt(config.get("api_key_encrypted", ""))
        base_url = config.get("base_url")
        model = config.get("default_model")
        cfg = config.get("config", {})
        if isinstance(cfg, str):
            import json
            try:
                cfg = json.loads(cfg)
            except Exception:
                cfg = {}
        # Pass embed_model into adapter config if available
        embed_model = config.get("embed_model")
        if embed_model:
            cfg["embed_model"] = embed_model
        adapters = {
            "openai": OpenAIAdapter,
            "claude": ClaudeAdapter,
            "gemini": GeminiAdapter,
            "deepseek": DeepSeekAdapter,
            "zhipu": ZhipuAdapter,
            "kimi": KimiAdapter,
        }
        cls = adapters.get(name)
        if cls:
            return cls(key, base_url, model, cfg)
        return None

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None, model: str | None = None, provider: str | None = None, temperature: float = 0.7) -> dict[str, Any]:
        start_time = time.time()
        chosen_provider = None
        fallback_used = False

        adapters = []
        if provider and provider in self._providers:
            adapters = [(provider, self._providers[provider])]
        else:
            adapters = [(name, self._providers[name]) for name in self._priority_order]

        last_error = ""
        error_classification = "unknown"
        for name, adapter in adapters:
            # Rate limit check
            if not adapter._check_rate_limit():
                logger.warning(f"Provider {name} rate limited ({len(adapter._call_history)} calls in {adapter._rate_limit_window}s)")
                last_error = f"Provider {name} rate limited"
                error_classification = "rate_limited"
                fallback_used = True
                continue

            for attempt in range(adapter.max_retries):
                try:
                    result = await asyncio.wait_for(
                        adapter.chat(messages, tools, model, temperature),
                        timeout=adapter.timeout
                    )
                    usage = result.get("usage", {})
                    adapter._record_call(
                        tokens_prompt=usage.get("prompt_tokens", 0),
                        tokens_completion=usage.get("completion_tokens", 0),
                        error="error" in result
                    )
                    if "error" not in result:
                        elapsed_ms = int((time.time() - start_time) * 1000)
                        chosen_provider = name
                        return {
                            **result,
                            "_provider": name,
                            "_elapsed_ms": elapsed_ms,
                            "_fallback_used": fallback_used,
                            "_cost_estimate": self._estimate_cost(name, usage),
                        }
                    last_error = result["error"]
                    if "Mock key" in last_error:
                        error_classification = "mock_key"
                        fallback_used = True
                        mock_result = await self._mock_adapter.chat(messages, tools, model, temperature)
                        elapsed_ms = int((time.time() - start_time) * 1000)
                        chosen_provider = "mock"
                        adapter._record_call(error=True)
                        return {
                            **mock_result,
                            "_provider": "mock",
                            "_elapsed_ms": elapsed_ms,
                            "_fallback_used": True,
                            "_fallback_reason": f"{name} has mock key",
                        }
                    # Real error from provider
                    adapter._record_call(error=True)
                    error_classification = self._classify_error(last_error)
                    if attempt < adapter.max_retries - 1:
                        backoff = min(2 ** attempt, 30)
                        logger.warning(f"Provider {name} attempt {attempt+1} failed: {last_error}. Retrying in {backoff}s...")
                        await asyncio.sleep(backoff)
                except asyncio.TimeoutError:
                    adapter._record_call(error=True)
                    last_error = f"Provider {name} timeout after {adapter.timeout}s"
                    error_classification = "timeout"
                    fallback_used = True
                    if attempt < adapter.max_retries - 1:
                        backoff = min(2 ** attempt, 30)
                        logger.warning(f"Provider {name} timeout. Retrying in {backoff}s...")
                        await asyncio.sleep(backoff)
                except Exception as e:
                    adapter._record_call(error=True)
                    last_error = str(e)
                    error_classification = self._classify_error(last_error)
                    fallback_used = True
                    if attempt < adapter.max_retries - 1:
                        backoff = min(2 ** attempt, 30)
                        logger.warning(f"Provider {name} exception: {last_error}. Retrying in {backoff}s...")
                        await asyncio.sleep(backoff)

        # All real providers failed or had mock keys - use mock adapter
        fallback_used = True
        logger.error(f"All providers failed. Last error: {last_error} (class: {error_classification})")
        mock_result = await self._mock_adapter.chat(messages, tools, model, temperature)
        elapsed_ms = int((time.time() - start_time) * 1000)
        return {
            **mock_result,
            "_provider": "mock",
            "_elapsed_ms": elapsed_ms,
            "_fallback_used": fallback_used,
            "_fallback_reason": f"All providers failed or mock. Last: {last_error}",
            "_error_classification": error_classification,
        }

    def _classify_error(self, error_msg: str) -> str:
        error_lower = error_msg.lower()
        if "timeout" in error_lower:
            return "timeout"
        if "rate" in error_lower or "too many" in error_lower or "429" in error_lower:
            return "rate_limited"
        if "auth" in error_lower or "key" in error_lower or "401" in error_lower or "403" in error_lower:
            return "auth_error"
        if "connect" in error_lower or "network" in error_lower or "dns" in error_lower:
            return "network_error"
        if "model" in error_lower or "not found" in error_lower:
            return "model_error"
        return "provider_error"

    def _estimate_cost(self, provider: str, usage: dict[str, Any]) -> dict[str, Any]:
        """Rough cost estimation in USD. Override with actual pricing."""
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        # Rough pricing per 1M tokens (placeholder)
        pricing = {
            "openai": {"prompt": 2.50, "completion": 10.00},
            "claude": {"prompt": 3.00, "completion": 15.00},
            "gemini": {"prompt": 0.50, "completion": 1.50},
            "deepseek": {"prompt": 0.14, "completion": 0.28},
            "zhipu": {"prompt": 1.00, "completion": 2.00},
            "kimi": {"prompt": 1.00, "completion": 2.00},
            "mock": {"prompt": 0.0, "completion": 0.0},
        }
        p = pricing.get(provider, {"prompt": 1.0, "completion": 2.0})
        cost = (prompt_tokens / 1_000_000) * p["prompt"] + (completion_tokens / 1_000_000) * p["completion"]
        return {
            "provider": provider,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "estimated_cost_usd": round(cost, 6),
        }

    async def embed(self, texts: list[str], provider: str | None = None) -> list[list[float]]:
        adapters = []
        if provider and provider in self._providers:
            adapters = [(provider, self._providers[provider])]
        else:
            adapters = [(name, self._providers[name]) for name in self._priority_order]
        for name, adapter in adapters:
            result = await adapter.embed(texts)
            if result:
                return result
        # Fallback to mock embeddings
        return await self._mock_adapter.embed(texts)

    async def health_check(self) -> list[dict[str, Any]]:
        """Perform lightweight health check on each provider."""
        results = []
        for name in self._priority_order:
            adapter = self._providers[name]
            health = {"provider": name, "configured": adapter.configured, "ok": False, "latency_ms": None, "error": None}
            if adapter.configured:
                import time
                start = time.time()
                try:
                    # Lightweight ping: embed a short text
                    emb = await adapter.embed(["ping"])
                    health["ok"] = bool(emb and emb[0])
                    health["latency_ms"] = int((time.time() - start) * 1000)
                except Exception as e:
                    health["error"] = str(e)
                    health["latency_ms"] = int((time.time() - start) * 1000)
            else:
                health["error"] = "Not configured (mock key or missing)"
            results.append(health)
        # Mock is always ok
        results.append({"provider": "mock", "configured": True, "ok": True, "latency_ms": 0, "error": None})
        return results

    def get_status(self) -> list[dict[str, Any]]:
        status = []
        for name in self._priority_order:
            adapter = self._providers[name]
            status.append({
                "provider": name,
                "available": adapter.configured or True,
                "configured": adapter.configured,
                "default_model": adapter.default_model,
                "priority": self._priority_order.index(name),
                "health": adapter.health_status,
            })
        # Always include mock
        status.append({
            "provider": "mock",
            "available": True,
            "configured": True,
            "default_model": "mock-model",
            "priority": -1,
            "health": self._mock_adapter.health_status,
        })
        return status

    def get_fallback_chain(self) -> list[str]:
        return list(self._fallback_chain) + ["mock"]
