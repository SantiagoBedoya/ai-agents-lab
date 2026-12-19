from typing import Any

from ..github import API_URL, request_json
from .base import Tool, ToolContext, truncate

_MAX_TEXT = 1500


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        head_sha = ctx.pull_request.head_sha
        if not head_sha:
            raise ValueError("Head SHA is unavailable for this pull request")

        base = f"{API_URL}/repos/{ctx.ref.owner}/{ctx.ref.repo}/commits/{head_sha}"
        check_data = request_json(f"{base}/check-runs?per_page=100")
        status_data = request_json(f"{base}/status")

        checks = []
        for run in check_data.get("check_runs", [])[:100]:
            output = run.get("output") or {}
            checks.append(
                {
                    "name": run.get("name", ""),
                    "status": run.get("status"),
                    "conclusion": run.get("conclusion"),
                    "title": output.get("title"),
                    "summary": truncate(output.get("summary"), _MAX_TEXT),
                    "url": run.get("html_url"),
                }
            )

        statuses = [
            {
                "context": status.get("context", ""),
                "state": status.get("state"),
                "description": truncate(status.get("description"), 300),
                "url": status.get("target_url"),
            }
            for status in status_data.get("statuses", [])[:100]
        ]

        return {
            "head_sha": head_sha,
            "state": status_data.get("state", "unknown"),
            "check_runs": checks,
            "statuses": statuses,
        }

    return Tool(
        name="get_ci_checks",
        description=(
            "Get CI check runs and commit statuses for the pull request head "
            "commit, including failing check summaries."
        ),
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=handler,
    )
