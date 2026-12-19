from typing import Any

from ..github import API_URL, request_json
from .base import Tool, ToolContext, optional_int, truncate

_MAX_COMMENTS = 100
_MAX_BODY = 1500


def build(ctx: ToolContext) -> Tool:
    def handler(args: dict[str, Any]) -> dict[str, Any]:
        limit = optional_int(
            args, "limit", default=50, maximum=_MAX_COMMENTS
        )
        assert limit is not None

        base = f"{API_URL}/repos/{ctx.ref.owner}/{ctx.ref.repo}"
        review_comments = request_json(
            f"{base}/pulls/{ctx.ref.number}/comments?per_page={limit}"
        )
        issue_comments = request_json(
            f"{base}/issues/{ctx.ref.number}/comments?per_page={limit}"
        )
        reviews = request_json(
            f"{base}/pulls/{ctx.ref.number}/reviews?per_page={limit}"
        )

        return {
            "review_comments": [
                {
                    "id": comment.get("id"),
                    "author": (comment.get("user") or {}).get("login", "unknown"),
                    "body": truncate(comment.get("body"), _MAX_BODY),
                    "path": comment.get("path"),
                    "line": comment.get("line") or comment.get("original_line"),
                    "created_at": comment.get("created_at"),
                    "in_reply_to_id": comment.get("in_reply_to_id"),
                }
                for comment in review_comments[:limit]
            ],
            "issue_comments": [
                {
                    "id": comment.get("id"),
                    "author": (comment.get("user") or {}).get("login", "unknown"),
                    "body": truncate(comment.get("body"), _MAX_BODY),
                    "created_at": comment.get("created_at"),
                }
                for comment in issue_comments[:limit]
            ],
            "reviews": [
                {
                    "id": review.get("id"),
                    "author": (review.get("user") or {}).get("login", "unknown"),
                    "state": review.get("state"),
                    "body": truncate(review.get("body"), _MAX_BODY),
                    "submitted_at": review.get("submitted_at"),
                }
                for review in reviews[:limit]
            ],
        }

    return Tool(
        name="get_existing_review_comments",
        description=(
            "List existing inline review comments, general comments, and reviews "
            "on this pull request. Use this to understand prior discussion and "
            "avoid duplicating feedback."
        ),
        parameters={
            "type": "object",
            "properties": {
                "limit": {
                    "anyOf": [
                        {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": _MAX_COMMENTS,
                        },
                        {"type": "null"},
                    ],
                    "description": "Maximum items to return per category (default 50, max 100), or null.",
                }
            },
            "required": ["limit"],
            "additionalProperties": False,
        },
        handler=handler,
    )
