"""Tests for real provider integration and fallback behavior."""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.provider_router import ProviderRouter, OpenAIAdapter, MockProviderAdapter


def test_openai_adapter_configured_with_real_key():
    adapter = OpenAIAdapter("sk-test-key-only-for-unit-tests", base_url="https://api.siliconflow.cn/v1", default_model="Pro/zai-org/GLM-4.7")
    assert adapter.configured is True
    assert adapter.default_model == "Pro/zai-org/GLM-4.7"


def test_openai_adapter_not_configured_with_mock_key():
    adapter = OpenAIAdapter("sk-mock-key")
    assert adapter.configured is False


@pytest.mark.asyncio
async def test_provider_router_chat_with_mock_fallback():
    """Verify that router falls back to mock when all providers are unconfigured."""
    router = ProviderRouter()
    router._mock_adapter = MockProviderAdapter("mock-key")
    result = await router.chat([
        {"role": "user", "content": "Test task"}
    ])
    assert result["_provider"] == "mock"
    assert result["_fallback_used"] is True
    assert "plan" in result


@pytest.mark.asyncio
async def test_provider_router_rate_limiting():
    """Verify rate limiting prevents excessive calls."""
    router = ProviderRouter()
    adapter = MockProviderAdapter("mock-key")
    adapter._rate_limit_max = 2
    adapter._rate_limit_window = 60
    adapter._call_history.clear()
    router._providers["mock"] = adapter
    router._priority_order = ["mock"]

    # First two calls should succeed
    r1 = await router.chat([{"role": "user", "content": "1"}], provider="mock")
    r2 = await router.chat([{"role": "user", "content": "2"}], provider="mock")
    assert r1["_provider"] == "mock"
    assert r2["_provider"] == "mock"

    # Third call should fail due to rate limit
    r3 = await router.chat([{"role": "user", "content": "3"}], provider="mock")
    assert r3["_fallback_used"] is True
    assert "rate limited" in r3.get("_fallback_reason", "").lower()


@pytest.mark.asyncio
async def test_provider_router_error_classification():
    router = ProviderRouter()
    assert router._classify_error("timeout after 30s") == "timeout"
    assert router._classify_error("rate limit exceeded 429") == "rate_limited"
    assert router._classify_error("invalid api key 401") == "auth_error"
    assert router._classify_error("connection refused") == "network_error"
    assert router._classify_error("model not found") == "model_error"
    assert router._classify_error("unknown server error") == "provider_error"


@pytest.mark.asyncio
async def test_provider_router_cost_estimate():
    router = ProviderRouter()
    cost = router._estimate_cost("openai", {"prompt_tokens": 1000, "completion_tokens": 500})
    assert cost["prompt_tokens"] == 1000
    assert cost["completion_tokens"] == 500
    assert cost["estimated_cost_usd"] > 0
