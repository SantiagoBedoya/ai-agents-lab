from typing import Any

from pr_reviewer.github import PRRef
from pr_reviewer.tools import build_tools
from pr_reviewer.tools.base import (
    Tool,
    ToolContext,
    ToolHandler,
    normalize_repo_path,
    optional_int,
    require_string,
    truncate,
)

from .dataset import EvalCase

_MAX_LINES = 400
_MAX_FULL_FILE_CHARS = 150_000
_MAX_PATCH_CHARS = 8000
_MAX_TOTAL_DIFF_CHARS = 32000
_MAX_SEARCH_RESULTS = 20


def _ref(case: EvalCase) -> str:
    return case.pull_request.head_sha or case.pull_request.head_ref


def _read_repo_text(case: EvalCase, path: str) -> str:
    root = case.repo_root.resolve()
    target = (root / path).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Path escapes repository root: {path!r}")
    if not target.is_file():
        raise ValueError(f"File not found: {path}")
    content = target.read_text(encoding="utf-8")
    if "\x00" in content:
        raise ValueError(f"File appears to be binary: {path}")
    return content


def _read_full_file(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = normalize_repo_path(require_string(args, "path"))
        content = _read_repo_text(case, path)
        if len(content) > _MAX_FULL_FILE_CHARS:
            raise ValueError(
                f"File is too large to read in one request ({len(content)} chars, "
                f"limit {_MAX_FULL_FILE_CHARS}); use read_file with "
                "start_line/end_line instead"
            )
        lines = content.splitlines()
        return {
            "path": path,
            "ref": _ref(case),
            "total_lines": len(lines),
            "content": "\n".join(lines),
        }

    return handler


def _read_file(case: EvalCase) -> ToolHandler:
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

        content = _read_repo_text(case, path)
        lines = content.splitlines()
        total_lines = len(lines)
        if total_lines == 0:
            return {
                "path": path,
                "ref": _ref(case),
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
            "ref": _ref(case),
            "total_lines": total_lines,
            "start_line": start_line,
            "end_line": last_line,
            "content": "\n".join(lines[start_line - 1 : last_line]),
            "has_more": last_line < total_lines,
        }

    return handler


def _get_pr_diff(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        path = args.get("path")
        if path is not None:
            path = require_string(args, "path")

        files = case.pull_request.files
        if path is not None:
            files = tuple(file for file in files if file.filename == path)
            if not files:
                available = ", ".join(
                    file.filename for file in case.pull_request.files
                )
                raise ValueError(
                    f"File not found in PR diff: {path}. Changed files: {available}"
                )

        remaining_budget = _MAX_TOTAL_DIFF_CHARS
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

    return handler


def _search_code(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        query = require_string(args, "query")
        path = args.get("path")
        if path is not None:
            path = require_string(args, "path")
        limit = optional_int(args, "limit", default=10, maximum=_MAX_SEARCH_RESULTS)
        assert limit is not None

        needle = query.casefold()
        root = case.repo_root.resolve()
        results: list[dict[str, Any]] = []
        total_count = 0

        for candidate in sorted(root.rglob("*")):
            if not candidate.is_file():
                continue
            relative = candidate.relative_to(root).as_posix()
            if path and not relative.startswith(path.lstrip("/")):
                continue
            try:
                content = candidate.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if "\x00" in content:
                continue
            matches: list[str] = []
            for line in content.splitlines():
                if needle in line.casefold():
                    matches.append(truncate(line.strip(), 500))
            if not matches:
                continue
            total_count += len(matches)
            results.append({"path": relative, "matches": matches[:5]})

        return {
            "total_count": total_count,
            "results": results[:limit],
        }

    return handler


def _get_pr_metadata(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        pull_request = case.pull_request
        metadata = case.metadata
        return {
            "number": pull_request.number,
            "title": pull_request.title,
            "body": truncate(pull_request.body, 4000),
            "state": metadata.get("state", "open"),
            "draft": metadata.get("draft", False),
            "merged": metadata.get("merged", False),
            "mergeable": metadata.get("mergeable", True),
            "author": pull_request.author,
            "html_url": metadata.get("html_url", ""),
            "created_at": metadata.get("created_at"),
            "updated_at": metadata.get("updated_at"),
            "base": {
                "ref": pull_request.base_ref,
                "sha": pull_request.base_sha,
            },
            "head": {
                "ref": pull_request.head_ref,
                "sha": pull_request.head_sha,
            },
            "additions": pull_request.additions,
            "deletions": pull_request.deletions,
            "changed_files": pull_request.changed_files,
            "labels": metadata.get("labels", []),
            "commits": metadata.get("commits", []),
        }

    return handler


def _get_existing_review_comments(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        optional_int(args, "limit", default=50, maximum=100)
        return {"review_comments": [], "issue_comments": [], "reviews": []}

    return handler


def _get_ci_checks(case: EvalCase) -> ToolHandler:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        metadata = case.metadata
        return {
            "head_sha": case.pull_request.head_sha,
            "state": metadata.get("ci_state", "success"),
            "check_runs": metadata.get("check_runs", []),
            "statuses": metadata.get("commit_statuses", []),
        }

    return handler


def build_local_tools(case: EvalCase) -> list[Tool]:
    ref = PRRef(
        owner=str(case.metadata.get("owner", "eval")),
        repo=str(case.metadata.get("repo", "repo")),
        number=case.pull_request.number,
    )
    production_tools = build_tools(
        ToolContext(ref=ref, pull_request=case.pull_request)
    )
    handlers: dict[str, ToolHandler] = {
        "read_full_file": _read_full_file(case),
        "read_file": _read_file(case),
        "get_pr_diff": _get_pr_diff(case),
        "search_code": _search_code(case),
        "get_existing_review_comments": _get_existing_review_comments(case),
        "get_ci_checks": _get_ci_checks(case),
        "get_pr_metadata": _get_pr_metadata(case),
    }
    tools: list[Tool] = []
    for tool in production_tools:
        handler = handlers.get(tool.name)
        if handler is None:
            raise ValueError(f"No local handler for production tool {tool.name!r}")
        tools.append(
            Tool(
                name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
                handler=handler,
            )
        )
    return tools
