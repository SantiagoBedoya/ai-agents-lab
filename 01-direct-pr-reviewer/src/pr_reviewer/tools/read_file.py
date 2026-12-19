from typing import Any

from .base import (
    Tool,
    ToolContext,
    fetch_repo_file,
    normalize_repo_path,
    optional_int,
    require_string,
)

_MAX_LINES = 400


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = normalize_repo_path(require_string(args, "path"))
        start_line = optional_int(args, "start_line", default=1)
        end_line = optional_int(args, "end_line")
        assert start_line is not None
        if end_line is not None and end_line < start_line:
            raise ValueError("end_line must be >= start_line")

        requested_end = (
            end_line if end_line is not None else start_line + _MAX_LINES - 1
        )
        effective_end = min(requested_end, start_line + _MAX_LINES - 1)

        ref, content = fetch_repo_file(ctx, path)
        lines = content.splitlines()
        total_lines = len(lines)
        if total_lines == 0:
            return {
                "path": path,
                "ref": ref,
                "total_lines": 0,
                "start_line": start_line,
                "end_line": 0,
                "content": "",
                "has_more": False,
            }
        if start_line > total_lines:
            raise ValueError(
                f"start_line {start_line} is beyond the end of the file "
                f"({total_lines} lines)"
            )

        last_line = min(effective_end, total_lines)
        return {
            "path": path,
            "ref": ref,
            "total_lines": total_lines,
            "start_line": start_line,
            "end_line": last_line,
            "content": "\n".join(lines[start_line - 1 : last_line]),
            "has_more": last_line < total_lines,
        }

    return Tool(
        name="read_file",
        description=(
            "Read a line range from a file at the pull request's head commit. "
            "Use this for targeted context around a diff hunk. For the complete "
            "file in one call, use read_full_file. Returns at most 400 lines per call."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Repository-relative file path.",
                },
                "start_line": {
                    "anyOf": [
                        {"type": "integer", "minimum": 1},
                        {"type": "null"},
                    ],
                    "description": "First line to return (1-based, default 1).",
                },
                "end_line": {
                    "anyOf": [
                        {"type": "integer", "minimum": 1},
                        {"type": "null"},
                    ],
                    "description": "Last line to return (1-based).",
                },
            },
            "required": ["path", "start_line", "end_line"],
            "additionalProperties": False,
        },
        handler=handler,
    )
