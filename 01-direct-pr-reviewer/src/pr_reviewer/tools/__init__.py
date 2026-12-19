from collections.abc import Sequence
from typing import Any

from .base import Tool, ToolContext, ToolHandler
from .get_ci_checks import build as build_get_ci_checks
from .get_existing_review_comments import (
    build as build_get_existing_review_comments,
)
from .get_pr_diff import build as build_get_pr_diff
from .get_pr_metadata import build as build_get_pr_metadata
from .read_file import build as build_read_file
from .read_full_file import build as build_read_full_file
from .search_code import build as build_search_code


def build_tools(ctx: ToolContext) -> list[Tool]:
    return [
        build_read_full_file(ctx),
        build_read_file(ctx),
        build_get_pr_diff(ctx),
        build_search_code(ctx),
        build_get_existing_review_comments(ctx),
        build_get_ci_checks(ctx),
        build_get_pr_metadata(ctx),
    ]


def tool_schemas(tools: Sequence[Tool]) -> list[dict[str, Any]]:
    return [tool.schema() for tool in tools]


def tool_handlers(tools: Sequence[Tool]) -> dict[str, ToolHandler]:
    return {tool.name: tool.handler for tool in tools}


__all__ = [
    "Tool",
    "ToolContext",
    "ToolHandler",
    "build_tools",
    "tool_handlers",
    "tool_schemas",
]
