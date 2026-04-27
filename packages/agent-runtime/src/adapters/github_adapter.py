from __future__ import annotations
import os
import random
from typing import Any


class GitHubAdapter:
    """Mock GitHub adapter. Does not call real GitHub API. Returns stable mock responses."""
    name = "github"
    risk_level = "medium"
    environment = "test"
    rollback_strategy = "revert_commit"
    owner = "enterprise-agent"
    input_schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["create_issue", "create_branch", "commit_file", "open_pr", "merge_pr", "revert_pr", "read_issue"]},
            "owner": {"type": "string"},
            "repo": {"type": "string"},
            "title": {"type": "string"},
            "head": {"type": "string"},
            "base": {"type": "string"},
            "body": {"type": "string"},
            "issue_number": {"type": "integer"},
            "number": {"type": "integer"},
            "sha": {"type": "string"},
        },
        "required": ["action"]
    }
    output_schema = {
        "type": "object",
        "properties": {
            "mock": {"type": "boolean"},
            "pr_url": {"type": "string"},
            "number": {"type": "integer"},
            "title": {"type": "string"},
        }
    }
    timeout_seconds = 30

    def __init__(self):
        self.token = os.getenv("GITHUB_TOKEN", "")

    async def create_issue(self, params: dict[str, Any]) -> dict[str, Any]:
        owner = params.get("owner", "example")
        repo = params.get("repo", "repo")
        issue_num = random.randint(1000, 9999)
        return {
            "mock": True,
            "issue_url": f"https://github.com/{owner}/{repo}/issues/{issue_num}",
            "number": issue_num,
            "title": params.get("title", "Untitled Issue"),
            "state": "open",
        }

    async def create_branch(self, params: dict[str, Any]) -> dict[str, Any]:
        owner = params.get("owner", "example")
        repo = params.get("repo", "repo")
        branch_name = params.get("branch_name", f"feature-branch-{random.randint(1000,9999)}")
        return {
            "mock": True,
            "branch_url": f"https://github.com/{owner}/{repo}/tree/{branch_name}",
            "branch_name": branch_name,
            "ref": f"refs/heads/{branch_name}",
        }

    async def commit_file(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "mock": True,
            "commit_sha": f"mock-{random.randint(10000000, 99999999)}",
            "message": params.get("message", "Mock commit"),
            "files_changed": params.get("files", []),
        }

    async def open_pr(self, params: dict[str, Any]) -> dict[str, Any]:
        owner = params.get("owner", "example")
        repo = params.get("repo", "repo")
        pr_num = random.randint(100, 999)
        return {
            "mock": True,
            "pr_url": f"https://github.com/{owner}/{repo}/pull/{pr_num}",
            "number": pr_num,
            "title": params.get("title", "Untitled PR"),
            "head": params.get("head", "feature-branch"),
            "base": params.get("base", "main"),
            "state": "open",
        }

    async def merge_pr(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "mock": True,
            "merged": True,
            "number": params.get("number", 1),
            "message": f"Merged PR #{params.get('number', 1)}",
        }

    async def revert_pr(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "mock": True,
            "reverted": True,
            "number": params.get("number", 1),
            "message": f"Reverted PR #{params.get('number', 1)}",
        }

    async def read_issue(self, params: dict[str, Any]) -> dict[str, Any]:
        owner = params.get("owner", "example")
        repo = params.get("repo", "repo")
        issue_number = params.get("issue_number", 1)
        return {
            "mock": True,
            "issue_url": f"https://github.com/{owner}/{repo}/issues/{issue_number}",
            "number": issue_number,
            "title": f"Mock Issue #{issue_number}",
            "body": "This is a mock issue for testing purposes.",
            "state": "open",
            "labels": ["bug", "mock"],
        }

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "read_issue")
        method = getattr(self, action, None)
        if method:
            return await method(params)
        return {"error": f"Unknown action: {action}", "mock": True}

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "")
        if action == "open_pr":
            return {"strategy": "close_pr", "steps": [f"Close PR #{result.get('number', 'unknown')}"]}
        if action == "merge_pr":
            return {"strategy": "revert_commit", "steps": [f"Revert merge commit for PR #{params.get('number', 'unknown')}"]}
        if action == "commit_file":
            return {"strategy": "revert_commit", "steps": [f"Revert commit {result.get('commit_sha', 'unknown')}"]}
        return {"strategy": "manual_compensation", "steps": ["Manual review and revert via GitHub UI"]}
