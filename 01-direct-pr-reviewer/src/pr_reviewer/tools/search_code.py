import os
from typing import Any
from urllib.parse import urlencode

from ..github import API_URL, request_json
from .base import Tool, ToolContext, optional_int, require_string, truncate

_MAX_RESULTS = 20


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        query = require_string(args, "query")
        path = args.get("path")
        if path is not None:
            path = require_string(args, "path")
        limit = optional_int(args, "limit", default=10, maximum=_MAX_RESULTS)
        assert limit is not None
        if not os.getenv("GITHUB_TOKEN"):
            raise RuntimeError("search_code requires GITHUB_TOKEN to be set")

        full_query = f"{query} repo:{ctx.ref.owner}/{ctx.ref.repo}"
        if path:
            full_query = f"{full_query} path:{path}"
        params = urlencode({"q": full_query, "per_page": limit})
        data = request_json(
            f"{API_URL}/search/code?{params}",
            accept="application/vnd.github.text-match+json",
        )

        results = []
        for item in data.get("items", [])[:limit]:
            matches = [
                truncate(match.get("fragment", ""), 500)
                for match in item.get("text_matches", [])[:5]
            ]
            results.append({"path": item.get("path", ""), "matches": matches})

        return {
            "total_count": data.get("total_count", 0),
            "results": results,
        }

    return Tool(
        name="search_code",
        description=(
            "Search repository code for a string or symbol to find usages and "
            "related code. Uses GitHub code search, which indexes the repository's "
            "default branch and requires GITHUB_TOKEN authentication."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query (symbol, function name, or text).",
                },
                "path": {
                    "anyOf": [
                        {"type": "string"},
                        {"type": "null"},
                    ],
                    "description": "Optional path prefix to limit the search, or null.",
                },
                "limit": {
                    "anyOf": [
                        {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": _MAX_RESULTS,
                        },
                        {"type": "null"},
                    ],
                    "description": "Maximum number of results (default 10, max 20), or null.",
                },
            },
            "required": ["query", "path", "limit"],
            "additionalProperties": False,
        },
        handler=handler,
    )
