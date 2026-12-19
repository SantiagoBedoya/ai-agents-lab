from typing import Any
from urllib.parse import quote

from ..github import API_URL, request_text
from .base import Tool, ToolContext, optional_int, require_string

_MAX_LINES = 400


def _normalize_path(path: str) -> str:
    path = path.strip().lstrip("/")
    if not path or "\\" in path or any(
        part in {"", ".", ".."} for part in path.split("/")
    ):
        raise ValueError(f"Invalid repository path: {path!r}")
    return path


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = _normalize_path(require_string(args, "path"))
        start_line = optional_int(args, "start_line", default=1)
        end_line = optional_int(args, "end_line")
        assert start_line is not None
        if end_line is not None and end_line < start_line:
            raise ValueError("end_line must be >= start_line")

        requested_end = (
            end_line if end_line is not None else start_line + _MAX_LINES - 1
        )
        effective_end = min(requested_end, start_line + _MAX_LINES - 1)

        ref = ctx.pull_request.head_sha or ctx.pull_request.head_ref
        safe_path = quote(path, safe="/")
        url = (
            f"{API_URL}/repos/{ctx.ref.owner}/{ctx.ref.repo}/contents/{safe_path}"
            f"?ref={quote(ref, safe='')}"
        )
        content = request_text(url)
        if "\x00" in content:
            raise ValueError(f"File appears to be binary: {path}")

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
            "Read a file from the repository at the pull request's head commit. "
            "Use this to inspect imports, surrounding functions, or full context "
            "around a diff hunk. Returns at most 400 lines per call; use "
            "start_line/end_line for large files."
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
