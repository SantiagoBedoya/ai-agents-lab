from typing import Any

from .base import Tool, ToolContext, require_string


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = args.get("path")
        if path is not None:
            path = require_string(args, "path")

        files = ctx.pull_request.files
        if path is not None:
            files = tuple(file for file in files if file.filename == path)
            if not files:
                available = ", ".join(file.filename for file in ctx.pull_request.files)
                raise ValueError(
                    f"File not found in PR diff: {path}. Changed files: {available}"
                )

        return {
            "files": [
                {
                    "filename": file.filename,
                    "status": file.status,
                    "additions": file.additions,
                    "deletions": file.deletions,
                    "patch": file.patch,
                }
                for file in files
            ]
        }

    return Tool(
        name="get_pr_diff",
        description=(
            "Return the changed files and unified diff patches of this pull request. "
            "Optionally pass a path to fetch the diff for a single file."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "anyOf": [
                        {"type": "string"},
                        {"type": "null"},
                    ],
                    "description": "Exact file path to return only that file's diff, or null for all files.",
                }
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        handler=handler,
    )
