from typing import Literal

from pydantic import BaseModel

Verdict = Literal["approve", "request_changes", "comment"]
Severity = Literal["blocker", "warning", "nit"]
Category = Literal["bug", "security", "performance", "tests", "style"]


class ReviewComment(BaseModel):
    file: str
    line: int
    severity: Severity
    category: Category
    message: str
    suggestion: str | None = None


class PRReview(BaseModel):
    summary: str
    verdict: Verdict
    comments: list[ReviewComment]
