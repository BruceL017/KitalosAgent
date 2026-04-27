"""Tests for RBAC and Policy Engine authorization boundaries."""
import pytest
from src.core.policy_engine import PolicyEngine, PermissionMode, RiskLevel, Role


def test_admin_has_full_access():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.ADMIN_FULL_ACCESS,
        tool_name="any_tool",
        risk_level=RiskLevel.CRITICAL,
        environment="production",
        operation_type="execute",
    )
    assert result["allowed"] is True
    assert result["requires_approval"] is False
    assert "Admin full access granted" in result["reason"]


def test_viewer_read_only():
    read_result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.READ_ONLY,
        tool_name="file.read",
        risk_level=RiskLevel.LOW,
        environment="test",
        operation_type="read",
    )
    assert read_result["allowed"] is True

    write_result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.READ_ONLY,
        tool_name="file.write",
        risk_level=RiskLevel.LOW,
        environment="test",
        operation_type="execute",
    )
    assert write_result["allowed"] is False
    assert "Read-only mode prohibits write operations" in write_result["reason"]


def test_operator_workspace_write():
    test_result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.WORKSPACE_WRITE,
        tool_name="file.write",
        risk_level=RiskLevel.LOW,
        environment="test",
        operation_type="execute",
    )
    assert test_result["allowed"] is True
    assert test_result["requires_approval"] is False

    prod_result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.WORKSPACE_WRITE,
        tool_name="file.write",
        risk_level=RiskLevel.LOW,
        environment="production",
        operation_type="execute",
    )
    assert prod_result["requires_approval"] is True
    assert "Production environment requires approval" in prod_result["reason"]


def test_rbac_role_enum():
    assert Role.ADMIN == "admin"
    assert Role.OPERATOR == "operator"
    assert Role.VIEWER == "viewer"
    assert len(list(Role)) == 3
