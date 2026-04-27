import pytest
from unittest.mock import AsyncMock, MagicMock

from src.core.provider_router import ProviderRouter


@pytest.mark.asyncio
async def test_health_check_mock_provider():
    router = ProviderRouter()
    router._mock_adapter = MagicMock()
    router._mock_adapter.embed = AsyncMock(return_value=[[0.1, 0.2]])
    router._priority_order = []
    health = await router.health_check()
    mock_health = [h for h in health if h["provider"] == "mock"]
    assert len(mock_health) == 1
    assert mock_health[0]["ok"] is True


@pytest.mark.asyncio
async def test_health_check_unconfigured_provider():
    router = ProviderRouter()
    adapter = MagicMock()
    adapter.configured = False
    adapter.embed = AsyncMock(return_value=[])
    router._providers = {"openai": adapter}
    router._priority_order = ["openai"]
    health = await router.health_check()
    openai_health = [h for h in health if h["provider"] == "openai"][0]
    assert openai_health["configured"] is False
    assert openai_health["ok"] is False
    assert "mock" in openai_health["error"].lower() or "not configured" in openai_health["error"].lower()
