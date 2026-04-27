from __future__ import annotations
from typing import Any
from enum import Enum


class PermissionMode(str, Enum):
    READ_ONLY = "read_only"
    WORKSPACE_WRITE = "workspace_write"
    APPROVAL_REQUIRED = "approval_required"
    ADMIN_FULL_ACCESS = "admin_full_access"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Role(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class PolicyEngine:
    """
    权限策略引擎
    - read_only: 只能读记忆、文档、代码、数据库
    - workspace_write: 可写测试产物、创建任务、修改测试分支、执行测试库 SQL
    - approval_required: 生产、高风险、不可天然回滚操作
    - admin_full_access: 管理员显式授予的临时高权限
    """

    @staticmethod
    def evaluate(
        permission_mode: PermissionMode,
        tool_name: str,
        risk_level: RiskLevel,
        environment: str,
        operation_type: str = "execute",
        rollback_available: bool = True,
    ) -> dict[str, Any]:
        result = {
            "allowed": False,
            "requires_approval": False,
            "reason": "",
            "effective_mode": permission_mode.value,
        }

        # admin_full_access 直接通过
        if permission_mode == PermissionMode.ADMIN_FULL_ACCESS:
            result["allowed"] = True
            result["reason"] = "Admin full access granted"
            return result

        # read_only 模式
        if permission_mode == PermissionMode.READ_ONLY:
            if operation_type == "read" or tool_name.startswith("memory.read") or tool_name.startswith("file.read"):
                result["allowed"] = True
                result["reason"] = "Read-only operation permitted"
            else:
                result["reason"] = "Read-only mode prohibits write operations"
            return result

        # workspace_write 模式
        if permission_mode == PermissionMode.WORKSPACE_WRITE:
            if environment == "production":
                result["requires_approval"] = True
                result["reason"] = "Production environment requires approval in workspace_write mode"
                return result
            if risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
                result["requires_approval"] = True
                result["reason"] = f"High risk ({risk_level.value}) requires approval"
                return result
            if not rollback_available:
                result["requires_approval"] = True
                result["reason"] = "No rollback strategy available, approval required"
                return result
            result["allowed"] = True
            result["reason"] = "Workspace write permitted"
            return result

        # approval_required 模式
        if permission_mode == PermissionMode.APPROVAL_REQUIRED:
            if risk_level == RiskLevel.LOW and environment == "test" and operation_type == "read":
                result["allowed"] = True
                result["reason"] = "Low risk test read auto-approved"
            else:
                result["requires_approval"] = True
                result["reason"] = "Approval required mode"
            return result

        return result

    @staticmethod
    def should_auto_approve(permission_mode: PermissionMode, risk_level: RiskLevel, environment: str) -> bool:
        if permission_mode == PermissionMode.ADMIN_FULL_ACCESS:
            return True
        if permission_mode == PermissionMode.READ_ONLY:
            return False
        if permission_mode == PermissionMode.WORKSPACE_WRITE:
            return risk_level in (RiskLevel.LOW, RiskLevel.MEDIUM) and environment == "test"
        if permission_mode == PermissionMode.APPROVAL_REQUIRED:
            return risk_level == RiskLevel.LOW and environment == "test"
        return False
