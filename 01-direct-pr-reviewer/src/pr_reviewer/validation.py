import re

from .github import PullRequest
from .schemas import PRReview

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def diff_line_numbers(patch: str | None) -> set[int] | None:
    if patch is None:
        return None

    valid: set[int] = set()
    new_line: int | None = None
    saw_hunk = False

    for line in patch.splitlines():
        if line.startswith("@@"):
            match = _HUNK_HEADER_RE.match(line)
            new_line = int(match.group(1)) if match else None
            if new_line is not None:
                saw_hunk = True
            continue
        if new_line is None:
            continue
        if line.startswith(("+", " ")):
            valid.add(new_line)
            new_line += 1
        elif line.startswith(("-", "\\")):
            continue

    return valid if saw_hunk else None


def sanitize_review(
    review: PRReview, pull_request: PullRequest
) -> tuple[PRReview, list[str]]:
    files_by_name = {file.filename: file for file in pull_request.files}
    valid_lines: dict[str, set[int] | None] = {}
    kept_comments = []
    warnings: list[str] = []

    for comment in review.comments:
        file = files_by_name.get(comment.file)
        if file is None:
            warnings.append(
                f"Dropped comment for {comment.file}:{comment.line}: "
                "file is not part of the PR diff"
            )
            continue
        if comment.line < 1:
            warnings.append(
                f"Dropped comment for {comment.file}:{comment.line}: "
                "line must be positive"
            )
            continue

        if comment.file not in valid_lines:
            valid_lines[comment.file] = diff_line_numbers(file.patch)
        allowed = valid_lines[comment.file]
        if allowed is not None and comment.line not in allowed:
            warnings.append(
                f"Dropped comment for {comment.file}:{comment.line}: "
                "line is not present in the PR diff"
            )
            continue

        kept_comments.append(comment)

    if len(kept_comments) == len(review.comments):
        return review, warnings
    return review.model_copy(update={"comments": kept_comments}), warnings
