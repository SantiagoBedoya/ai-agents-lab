import unittest

from pr_reviewer.llm import LLMResponse, ToolCall
from pr_reviewer.schemas import PRReview, ReviewComment
from pr_reviewer.validation import diff_line_numbers

from evals.dataset import (
    DEFAULT_CASES_DIR,
    ExpectedIssue,
    discover_cases,
    load_case,
    validate_dataset,
)
from evals.local_tools import build_local_tools
from evals.runner import build_report, run_case
from evals.scoring import compute_metrics, is_passing, score_comments


class ReviewLLM:
    def __init__(self, review: PRReview) -> None:
        self.review = review
        self.calls = 0

    def complete(self, messages, tools=None, response_schema=None) -> LLMResponse:
        self.calls += 1
        return LLMResponse(content=self.review.model_dump_json(), tool_calls=())


class ToolUsingLLM:
    def __init__(self, review_json: str) -> None:
        self.review_json = review_json
        self.calls: list[list[dict]] = []

    def complete(self, messages, tools=None, response_schema=None) -> LLMResponse:
        self.calls.append(list(messages))
        if len(self.calls) == 1:
            call = ToolCall(
                id="call-1",
                name="read_full_file",
                arguments='{"path": "app/users.py"}',
            )
            return LLMResponse(content=None, tool_calls=(call,))
        return LLMResponse(content=self.review_json, tool_calls=())


def review_for_case(case) -> PRReview:
    comments = []
    for issue in case.expected:
        file = next(f for f in case.pull_request.files if f.filename == issue.file)
        valid = diff_line_numbers(file.patch) or set()
        line = next(
            number
            for number in range(issue.line_start, issue.line_end + 1)
            if number in valid
        )
        comments.append(
            ReviewComment(
                file=issue.file,
                line=line,
                severity=issue.severity or "warning",
                category=issue.category,
                message=issue.description or issue.id,
                suggestion=None,
            )
        )
    return PRReview(
        summary="Seeded review.",
        verdict="request_changes" if comments else "approve",
        comments=comments,
    )


class DatasetTests(unittest.TestCase):
    def test_dataset_is_valid_and_covers_categories(self) -> None:
        cases = discover_cases()
        self.assertGreaterEqual(len(cases), 12)
        self.assertEqual(len({case.name for case in cases}), len(cases))
        self.assertEqual(validate_dataset(cases), [])
        categories = {issue.category for case in cases for issue in case.expected}
        self.assertEqual(
            categories,
            {"bug", "security", "performance", "tests", "style"},
        )

    def test_diff_parses_into_pull_request(self) -> None:
        case = load_case(DEFAULT_CASES_DIR / "001-sql-injection")
        self.assertEqual(case.pull_request.title, "Add user lookup helper")
        self.assertEqual(case.pull_request.changed_files, 1)
        self.assertEqual(case.pull_request.additions, 5)
        file = case.pull_request.files[0]
        self.assertEqual(file.filename, "app/users.py")
        self.assertEqual(file.status, "added")
        self.assertIn("cursor.execute(query)", file.patch or "")

    def test_local_tools_read_snapshot(self) -> None:
        case = load_case(DEFAULT_CASES_DIR / "001-sql-injection")
        tools = {tool.name: tool for tool in build_local_tools(case)}
        self.assertEqual(
            set(tools),
            {
                "read_full_file",
                "read_file",
                "get_pr_diff",
                "search_code",
                "get_existing_review_comments",
                "get_ci_checks",
                "get_pr_metadata",
            },
        )

        full = tools["read_full_file"].handler({"path": "app/users.py"})
        self.assertEqual(full["total_lines"], 5)
        self.assertIn("get_user_by_email", full["content"])

        ranged = tools["read_file"].handler(
            {"path": "app/users.py", "start_line": 3, "end_line": 4}
        )
        self.assertIn('query = f"SELECT', ranged["content"])
        self.assertIn("cursor.execute(query)", ranged["content"])

        diff = tools["get_pr_diff"].handler({"path": "app/users.py"})
        self.assertEqual(diff["files"][0]["filename"], "app/users.py")
        self.assertFalse(diff["truncated"])

        metadata = tools["get_pr_metadata"].handler({})
        self.assertEqual(metadata["title"], "Add user lookup helper")

        comments = tools["get_existing_review_comments"].handler({"limit": 10})
        self.assertEqual(comments["review_comments"], [])

        checks = tools["get_ci_checks"].handler({})
        self.assertEqual(checks["state"], "success")

        with self.assertRaises(ValueError):
            tools["read_full_file"].handler({"path": "../secret"})
        with self.assertRaises(ValueError):
            tools["read_full_file"].handler({"path": "app/missing.py"})

    def test_local_search_code(self) -> None:
        case = load_case(DEFAULT_CASES_DIR / "010-insecure-random-token")
        tools = {tool.name: tool for tool in build_local_tools(case)}
        result = tools["search_code"].handler(
            {"query": "random.choice", "path": None, "limit": 5}
        )
        self.assertEqual(result["results"][0]["path"], "src/reset.py")
        self.assertGreaterEqual(result["total_count"], 1)


class ScoringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.issue = ExpectedIssue(
            id="sql-injection",
            file="app/users.py",
            line_start=3,
            line_end=4,
            category="security",
            severity="blocker",
            description="SQL injection",
        )

    def test_exact_match_scores_perfectly(self) -> None:
        comment = ReviewComment(
            file="app/users.py",
            line=4,
            severity="blocker",
            category="security",
            message="bad",
        )
        score = score_comments([comment], [self.issue])
        self.assertEqual(score.metrics.tp, 1)
        self.assertEqual(score.metrics.fp, 0)
        self.assertEqual(score.metrics.fn, 0)
        self.assertEqual(score.metrics.precision, 1.0)
        self.assertEqual(score.metrics.recall, 1.0)
        self.assertTrue(is_passing(score, 1.0, 0.5))

    def test_wrong_line_or_category_is_miss(self) -> None:
        wrong_line = ReviewComment(
            file="app/users.py",
            line=5,
            severity="blocker",
            category="security",
            message="bad",
        )
        wrong_category = ReviewComment(
            file="app/users.py",
            line=3,
            severity="blocker",
            category="bug",
            message="bad",
        )
        for comment in (wrong_line, wrong_category):
            score = score_comments([comment], [self.issue])
            self.assertEqual(score.metrics.tp, 0)
            self.assertEqual(score.metrics.fp, 1)
            self.assertEqual(score.metrics.fn, 1)
            self.assertEqual(score.missed_issue_ids, ("sql-injection",))
            self.assertFalse(is_passing(score, 1.0, 0.5))

    def test_matching_is_one_to_one(self) -> None:
        other = ExpectedIssue(
            id="other",
            file="app/users.py",
            line_start=3,
            line_end=4,
            category="security",
        )
        comment = ReviewComment(
            file="app/users.py",
            line=3,
            severity="blocker",
            category="security",
            message="bad",
        )
        score = score_comments([comment, comment], [self.issue, other])
        self.assertEqual(score.metrics.tp, 2)
        self.assertEqual(score.metrics.fp, 0)
        self.assertEqual(score.metrics.fn, 0)

        single = score_comments([comment], [self.issue, other])
        self.assertEqual(single.metrics.tp, 1)
        self.assertEqual(single.metrics.fn, 1)

    def test_clean_case_scoring(self) -> None:
        clean = score_comments([], [])
        self.assertEqual(clean.metrics.precision, 1.0)
        self.assertEqual(clean.metrics.recall, 1.0)
        self.assertEqual(clean.metrics.f1, 1.0)

        extra = score_comments(
            [
                ReviewComment(
                    file="src/utils.py",
                    line=1,
                    severity="nit",
                    category="style",
                    message="nitpick",
                )
            ],
            [],
        )
        self.assertEqual(extra.metrics.fp, 1)
        self.assertEqual(extra.metrics.precision, 0.0)
        self.assertFalse(is_passing(extra, 1.0, 0.5))

    def test_compute_metrics_edge_cases(self) -> None:
        self.assertEqual(compute_metrics(0, 0, 0).f1, 1.0)
        self.assertEqual(compute_metrics(0, 0, 1).precision, 0.0)
        self.assertEqual(compute_metrics(0, 1, 0).recall, 1.0)


class RunnerTests(unittest.TestCase):
    def test_run_case_with_expected_comments(self) -> None:
        for case in discover_cases():
            with self.subTest(case=case.name):
                review = review_for_case(case)
                result = run_case(case, ReviewLLM(review))
                self.assertIsNone(result.error)
                self.assertIsNotNone(result.score)
                self.assertIsNotNone(result.review)
                self.assertEqual(result.score.metrics.tp, len(case.expected))
                self.assertEqual(result.score.metrics.fp, 0)
                self.assertEqual(result.score.metrics.fn, 0)
                self.assertEqual(result.warnings, ())

    def test_run_case_executes_local_tool(self) -> None:
        case = load_case(DEFAULT_CASES_DIR / "001-sql-injection")
        review = review_for_case(case)
        llm = ToolUsingLLM(review.model_dump_json())
        result = run_case(case, llm)
        self.assertEqual(len(llm.calls), 2)
        tool_message = llm.calls[1][-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertIn("get_user_by_email", tool_message["content"])
        self.assertEqual(result.score.metrics.tp, 1)
        self.assertEqual(result.score.metrics.fp, 0)

    def test_build_report_aggregates(self) -> None:
        cases = [
            load_case(DEFAULT_CASES_DIR / "001-sql-injection"),
            load_case(DEFAULT_CASES_DIR / "013-clean-refactor"),
        ]
        results = [run_case(case, ReviewLLM(review_for_case(case))) for case in cases]
        report = build_report(results, 1.0, 0.5)
        self.assertEqual(report["aggregate"]["cases"], 2)
        self.assertEqual(report["aggregate"]["passed"], 2)
        self.assertEqual(report["aggregate"]["errors"], 0)
        self.assertEqual(report["aggregate"]["tp"], 1)
        self.assertEqual(report["aggregate"]["fp"], 0)
        self.assertEqual(report["aggregate"]["fn"], 0)
        self.assertEqual(report["aggregate"]["precision"], 1.0)
        self.assertEqual(report["aggregate"]["recall"], 1.0)


if __name__ == "__main__":
    unittest.main()
