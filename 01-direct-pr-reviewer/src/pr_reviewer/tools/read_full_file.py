from typing import Any

from .base import (
    Tool,
    ToolContext,
    fetch_repo_file,
    normalize_repo_path,
    require_string,
)

_MAX_CHARS = 150_000


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = normalize_repo_path(require_string(args, "path"))
        ref, content = fetch_repo_file(ctx, path)
        if len(content) > _MAX_CHARS:
            raise ValueError(
                f"File is too large to read in one request ({len(content)} chars, "
                f"limit {_MAX_CHARS}); use read_file with start_line/end_line instead"
            )
        lines = content.splitlines()
        return {
            "path": path,
            "ref": ref,
            "total_lines": len(lines),
            "content": "\n".join(lines),
        }

    return Tool(
        name="read_full_file",
        description=(
            "Read an entire file from the repository at the pull request's head commit "
            "in a single call. Prefer this over paging through read_file when you need "
            "the whole file. Very large files return an error; use read_file ranges then."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Repository-relative file path.",
                }
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        handler=handler,
    )
