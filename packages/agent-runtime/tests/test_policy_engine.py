"""Tests for Policy Engine"""
import pytest
from src.core.policy_engine import PolicyEngine, PermissionMode, RiskLevel


def test_admin_full_access():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.ADMIN_FULL_ACCESS,
        tool_name="any_tool",
        risk_level=RiskLevel.CRITICAL,
        environment="production"
    )
    assert result["allowed"] is True
    assert result["requires_approval"] is False


def test_read_only_allows_reads():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.READ_ONLY,
        tool_name="memory.read",
        risk_level=RiskLevel.LOW,
        environment="test",
        operation_type="read"
    )
    assert result["allowed"] is True


def test_read_only_blocks_writes():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.READ_ONLY,
        tool_name="github.create_pr",
        risk_level=RiskLevel.MEDIUM,
        environment="test",
        operation_type="execute"
    )
    assert result["allowed"] is False
    assert result["requires_approval"] is False


def test_workspace_write_auto_approves_test_low_risk():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.WORKSPACE_WRITE,
        tool_name="file.write",
        risk_level=RiskLevel.LOW,
        environment="test"
    )
    assert result["allowed"] is True
    assert result["requires_approval"] is False


def test_workspace_write_requires_approval_for_production():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.WORKSPACE_WRITE,
        tool_name="supabase.execute_sql",
        risk_level=RiskLevel.HIGH,
        environment="production"
    )
    assert result["requires_approval"] is True


def test_workspace_write_requires_approval_for_high_risk():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.WORKSPACE_WRITE,
        tool_name="supabase.execute_sql",
        risk_level=RiskLevel.HIGH,
        environment="test"
    )
    assert result["requires_approval"] is True


def test_approval_required_mode():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.APPROVAL_REQUIRED,
        tool_name="any_tool",
        risk_level=RiskLevel.LOW,
        environment="test",
        operation_type="read"
    )
    assert result["allowed"] is True
    assert result["requires_approval"] is False


def test_approval_required_blocks_execution():
    result = PolicyEngine.evaluate(
        permission_mode=PermissionMode.APPROVAL_REQUIRED,
        tool_name="github.merge_pr",
        risk_level=RiskLevel.MEDIUM,
        environment="test",
        operation_type="execute"
    )
    assert result["requires_approval"] is True


def test_auto_approve_rules():
    assert PolicyEngine.should_auto_approve(PermissionMode.ADMIN_FULL_ACCESS, RiskLevel.CRITICAL, "production") is True
    assert PolicyEngine.should_auto_approve(PermissionMode.READ_ONLY, RiskLevel.LOW, "test") is False
    assert PolicyEngine.should_auto_approve(PermissionMode.WORKSPACE_WRITE, RiskLevel.LOW, "test") is True
    assert PolicyEngine.should_auto_approve(PermissionMode.WORKSPACE_WRITE, RiskLevel.HIGH, "test") is False
    assert PolicyEngine.should_auto_approve(PermissionMode.APPROVAL_REQUIRED, RiskLevel.LOW, "test") is True
    assert PolicyEngine.should_auto_approve(PermissionMode.APPROVAL_REQUIRED, RiskLevel.MEDIUM, "test") is False
