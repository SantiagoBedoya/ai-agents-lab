from typing import Any

from .base import Tool, ToolContext, require_string

_MAX_PATCH_CHARS = 8000
_MAX_TOTAL_CHARS = 32000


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

        remaining_budget = _MAX_TOTAL_CHARS
        truncated = False
        output_files = []
        for file in files:
            entry: dict[str, Any] = {
                "filename": file.filename,
                "status": file.status,
                "additions": file.additions,
                "deletions": file.deletions,
                "patch": None,
                "patch_truncated": False,
            }
            if file.patch:
                if remaining_budget <= 0:
                    entry["patch_omitted"] = True
                    truncated = True
                else:
                    limit = min(_MAX_PATCH_CHARS, remaining_budget)
                    patch = file.patch
                    if len(patch) > limit:
                        patch = f"{patch[:limit]}\n… [truncated]"
                        entry["patch_truncated"] = True
                        truncated = True
                    remaining_budget -= min(len(file.patch), limit)
                    entry["patch"] = patch
            output_files.append(entry)

        return {"files": output_files, "truncated": truncated}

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
