from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from ..github import API_URL, PRRef, PullRequest, request_text

ToolHandler = Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class ToolContext:
    ref: PRRef
    pull_request: PullRequest


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
                "strict": True,
            },
        }


def require_string(args: dict[str, Any], name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def optional_int(
    args: dict[str, Any],
    name: str,
    *,
    default: int | None = None,
    minimum: int = 1,
    maximum: int | None = None,
) -> int | None:
    value = args.get(name)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return value


def truncate(text: str | None, limit: int) -> str:
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return f"{text[:limit]}… [truncated]"


def normalize_repo_path(path: str) -> str:
    path = path.strip().lstrip("/")
    if (
        not path
        or "\\" in path
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise ValueError(f"Invalid repository path: {path!r}")
    return path


def fetch_repo_file(ctx: ToolContext, path: str) -> tuple[str, str]:
    ref = ctx.pull_request.head_sha or ctx.pull_request.head_ref
    safe_path = quote(path, safe="/")
    url = (
        f"{API_URL}/repos/{ctx.ref.owner}/{ctx.ref.repo}/contents/{safe_path}"
        f"?ref={quote(ref, safe='')}"
    )
    content = request_text(url)
    if "\x00" in content:
        raise ValueError(f"File appears to be binary: {path}")
    return ref, content
