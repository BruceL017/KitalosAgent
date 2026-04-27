"""Tests for Provider Router"""
import pytest
import asyncio
from src.core.provider_router import ProviderRouter, MockProviderAdapter, OpenAIAdapter


@pytest.mark.asyncio
async def test_mock_provider_chat():
    adapter = MockProviderAdapter("mock-key")
    result = await adapter.chat([
        {"role": "system", "content": "You are a planner"},
        {"role": "user", "content": "Fix the login bug"}
    ])
    assert "content" in result
    assert "plan" in result
    assert result["mock"] is True
    assert isinstance(result["plan"], list)
    assert len(result["plan"]) > 0


@pytest.mark.asyncio
async def test_mock_provider_chat_generates_plan_for_report():
    adapter = MockProviderAdapter("mock-key")
    result = await adapter.chat([
        {"role": "user", "content": "Generate competitor research report"}
    ])
    plan = result["plan"]
    assert any(step.get("type") == "subagent" for step in plan)


@pytest.mark.asyncio
async def test_mock_provider_embed():
    adapter = MockProviderAdapter("mock-key")
    embeddings = await adapter.embed(["hello world", "test query"])
    assert len(embeddings) == 2
    assert len(embeddings[0]) == 1536


@pytest.mark.asyncio
async def test_provider_router_status():
    router = ProviderRouter()
    status = router.get_status()
    assert any(s["provider"] == "mock" for s in status)


def test_openai_adapter_mock_key():
    adapter = OpenAIAdapter("sk-mock-key")
    assert adapter.configured is False


def test_openai_adapter_real_key():
    adapter = OpenAIAdapter("sk-test-key-only-for-unit-tests")
    assert adapter.configured is True


@pytest.mark.asyncio
async def test_provider_router_chat_fallback_to_mock():
    router = ProviderRouter()
    router._mock_adapter = MockProviderAdapter("mock-key")
    result = await router.chat([
        {"role": "user", "content": "Test task"}
    ])
    assert "_provider" in result
    assert result["_provider"] == "mock"
    assert "plan" in result
