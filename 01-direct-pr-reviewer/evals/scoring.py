from collections.abc import Sequence
from dataclasses import dataclass

from pr_reviewer.schemas import ReviewComment

from .dataset import ExpectedIssue


@dataclass(frozen=True)
class Metrics:
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True)
class Match:
    issue_id: str
    comment_index: int
    comment: ReviewComment


@dataclass(frozen=True)
class Score:
    metrics: Metrics
    matched: tuple[Match, ...]
    missed_issue_ids: tuple[str, ...]
    false_positive_comment_indices: tuple[int, ...]


def compute_metrics(tp: int, fp: int, fn: int) -> Metrics:
    predicted = tp + fp
    expected = tp + fn
    precision = (tp / predicted) if predicted else (1.0 if expected == 0 else 0.0)
    recall = (tp / expected) if expected else 1.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )
    return Metrics(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def _compatible(comment: ReviewComment, issue: ExpectedIssue) -> bool:
    return (
        comment.file == issue.file
        and issue.line_start <= comment.line <= issue.line_end
        and comment.category == issue.category
    )


def _maximum_matching(
    comments: Sequence[ReviewComment],
    issues: Sequence[ExpectedIssue],
) -> list[int]:
    adjacency = [
        [index for index, issue in enumerate(issues) if _compatible(comment, issue)]
        for comment in comments
    ]
    match_issue_to_comment = [-1] * len(issues)

    def augment(comment_index: int, seen: set[int]) -> bool:
        for issue_index in adjacency[comment_index]:
            if issue_index in seen:
                continue
            seen.add(issue_index)
            current = match_issue_to_comment[issue_index]
            if current == -1 or augment(current, seen):
                match_issue_to_comment[issue_index] = comment_index
                return True
        return False

    for comment_index in range(len(comments)):
        augment(comment_index, set())
    return match_issue_to_comment


def score_comments(
    comments: Sequence[ReviewComment],
    issues: Sequence[ExpectedIssue],
) -> Score:
    match_issue_to_comment = _maximum_matching(comments, issues)
    matched: list[Match] = []
    matched_comment_indices: set[int] = set()
    missed: list[str] = []

    for issue_index, issue in enumerate(issues):
        comment_index = match_issue_to_comment[issue_index]
        if comment_index == -1:
            missed.append(issue.id)
            continue
        matched_comment_indices.add(comment_index)
        matched.append(
            Match(
                issue_id=issue.id,
                comment_index=comment_index,
                comment=comments[comment_index],
            )
        )

    false_positives = [
        index
        for index in range(len(comments))
        if index not in matched_comment_indices
    ]
    tp = len(matched)
    fp = len(false_positives)
    fn = len(missed)
    return Score(
        metrics=compute_metrics(tp, fp, fn),
        matched=tuple(matched),
        missed_issue_ids=tuple(missed),
        false_positive_comment_indices=tuple(false_positives),
    )


def is_passing(score: Score, min_recall: float, min_precision: float) -> bool:
    return (
        score.metrics.recall >= min_recall
        and score.metrics.precision >= min_precision
    )
