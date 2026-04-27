import pytest
from src.adapters.tool_registry import registry


@pytest.mark.asyncio
async def test_validate_input_valid_file_write():
    result = registry.validate_input("file.write", {"path": "/tmp/test.txt", "content": "hello"})
    assert result["valid"] is True


@pytest.mark.asyncio
async def test_validate_input_missing_required_field():
    result = registry.validate_input("file.write", {"path": "/tmp/test.txt"})
    assert result["valid"] is False
    assert any("content" in e for e in result.get("errors", []))


@pytest.mark.asyncio
async def test_validate_input_wrong_type():
    result = registry.validate_input("file.write", {"path": 123, "content": "hello"})
    assert result["valid"] is False


@pytest.mark.asyncio
async def test_validate_input_unknown_tool():
    result = registry.validate_input("nonexistent.tool", {})
    assert result["valid"] is False
    assert "not found" in str(result.get("errors", []))


@pytest.mark.asyncio
async def test_validate_input_github_action_required():
    result = registry.validate_input("github", {"owner": "test", "repo": "repo"})
    assert result["valid"] is False
    assert any("action" in e for e in result.get("errors", []))


@pytest.mark.asyncio
async def test_validate_input_github_valid():
    result = registry.validate_input("github", {"action": "read_issue", "owner": "test", "repo": "repo"})
    assert result["valid"] is True
