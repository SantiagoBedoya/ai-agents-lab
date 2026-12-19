from typing import Any

from ..github import API_URL, request_json
from .base import Tool, ToolContext, truncate

_MAX_BODY = 4000
_MAX_COMMITS = 20


def _first_line(message: str | None) -> str:
    if not message:
        return ""
    stripped = message.strip()
    return stripped.splitlines()[0] if stripped else ""


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        base = f"{API_URL}/repos/{ctx.ref.owner}/{ctx.ref.repo}"
        pr_data = request_json(f"{base}/pulls/{ctx.ref.number}")
        commits_data = request_json(
            f"{base}/pulls/{ctx.ref.number}/commits?per_page={_MAX_COMMITS}"
        )

        base_branch = pr_data.get("base") or {}
        head_branch = pr_data.get("head") or {}

        commits = []
        for commit in commits_data[:_MAX_COMMITS]:
            commit_info = commit.get("commit") or {}
            author_info = commit_info.get("author") or {}
            commits.append(
                {
                    "sha": commit.get("sha"),
                    "message": _first_line(commit_info.get("message")),
                    "author": (commit.get("author") or {}).get("login")
                    or author_info.get("name"),
                    "date": author_info.get("date"),
                }
            )

        return {
            "number": pr_data.get("number"),
            "title": pr_data.get("title"),
            "body": truncate(pr_data.get("body"), _MAX_BODY),
            "state": pr_data.get("state"),
            "draft": pr_data.get("draft"),
            "merged": pr_data.get("merged"),
            "mergeable": pr_data.get("mergeable"),
            "author": (pr_data.get("user") or {}).get("login", "unknown"),
            "html_url": pr_data.get("html_url"),
            "created_at": pr_data.get("created_at"),
            "updated_at": pr_data.get("updated_at"),
            "base": {
                "ref": base_branch.get("ref"),
                "sha": base_branch.get("sha"),
            },
            "head": {
                "ref": head_branch.get("ref"),
                "sha": head_branch.get("sha"),
            },
            "additions": pr_data.get("additions", 0),
            "deletions": pr_data.get("deletions", 0),
            "changed_files": pr_data.get("changed_files", 0),
            "labels": [
                label.get("name")
                for label in (pr_data.get("labels") or [])
                if label.get("name")
            ],
            "commits": commits,
        }

    return Tool(
        name="get_pr_metadata",
        description=(
            "Get full metadata for this pull request: title, description, state, "
            "branches and SHAs, stats, labels, and recent commits."
        ),
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=handler,
    )
