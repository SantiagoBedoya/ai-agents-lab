import fnmatch
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import click
from dotenv import load_dotenv

from pr_reviewer.agent import run_agent_loop
from pr_reviewer.llm import LLM, create_llm
from pr_reviewer.prompts import build_review_messages
from pr_reviewer.schemas import PRReview
from pr_reviewer.tools import tool_handlers, tool_schemas
from pr_reviewer.validation import sanitize_review

from .dataset import DEFAULT_CASES_DIR, EvalCase, discover_cases, validate_dataset
from .local_tools import build_local_tools
from .scoring import Score, compute_metrics, is_passing, score_comments


@dataclass(frozen=True)
class CaseResult:
    case: EvalCase
    review: PRReview | None
    score: Score | None
    warnings: tuple[str, ...] = ()
    error: str | None = None


def run_case(case: EvalCase, llm: LLM, max_iterations: int = 30) -> CaseResult:
    messages = build_review_messages(case.pull_request)
    tools = build_local_tools(case)
    raw_review = run_agent_loop(
        messages,
        tools=tool_schemas(tools),
        tool_handlers=tool_handlers(tools),
        llm=llm,
        response_schema=PRReview,
        max_iterations=max_iterations,
    )
    review = PRReview.model_validate_json(raw_review)
    review, warnings = sanitize_review(review, case.pull_request)
    score = score_comments(review.comments, case.expected)
    return CaseResult(
        case=case,
        review=review,
        score=score,
        warnings=tuple(warnings),
    )


def run_cases(
    cases: list[EvalCase],
    llm: LLM,
    max_iterations: int = 30,
) -> list[CaseResult]:
    results: list[CaseResult] = []
    for case in cases:
        try:
            results.append(run_case(case, llm, max_iterations=max_iterations))
        except Exception as exc:
            results.append(
                CaseResult(
                    case=case,
                    review=None,
                    score=None,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
    return results


def _select_cases(cases: list[EvalCase], patterns: tuple[str, ...]) -> list[EvalCase]:
    if not patterns:
        return cases
    return [
        case
        for case in cases
        if any(
            case.name.startswith(pattern) or fnmatch.fnmatch(case.name, pattern)
            for pattern in patterns
        )
    ]


def build_report(
    results: list[CaseResult],
    min_recall: float,
    min_precision: float,
) -> dict[str, Any]:
    case_entries: list[dict[str, Any]] = []
    tp = fp = fn = 0
    passed_count = 0
    errors_count = 0

    for result in results:
        entry: dict[str, Any] = {
            "name": result.case.name,
            "error": result.error,
            "warnings": list(result.warnings),
            "expected": [asdict(issue) for issue in result.case.expected],
        }
        if result.error is not None or result.score is None or result.review is None:
            errors_count += 1
            entry["passed"] = False
            case_entries.append(entry)
            continue

        metrics = result.score.metrics
        passed = is_passing(result.score, min_recall, min_precision)
        if passed:
            passed_count += 1
        tp += metrics.tp
        fp += metrics.fp
        fn += metrics.fn
        entry.update(
            {
                "passed": passed,
                "metrics": asdict(metrics),
                "missed_issue_ids": list(result.score.missed_issue_ids),
                "false_positive_comment_indices": list(
                    result.score.false_positive_comment_indices
                ),
                "predicted": result.review.model_dump(),
            }
        )
        case_entries.append(entry)

    aggregate = asdict(compute_metrics(tp, fp, fn))
    aggregate.update(
        {
            "cases": len(results),
            "passed": passed_count,
            "errors": errors_count,
        }
    )
    return {
        "min_recall": min_recall,
        "min_precision": min_precision,
        "aggregate": aggregate,
        "cases": case_entries,
    }


@click.command()
@click.option(
    "--cases-dir",
    type=click.Path(path_type=Path, file_okay=False),
    default=DEFAULT_CASES_DIR,
    show_default=True,
    help="Directory containing eval case folders.",
)
@click.option(
    "--case",
    "case_patterns",
    multiple=True,
    help="Case name, prefix, or glob to run (repeatable).",
)
@click.option("--provider", default=None, help="LLM provider (default: env or openai).")
@click.option("--model", default=None, help="Model override for the provider.")
@click.option(
    "--temperature",
    type=click.FloatRange(0.0, 2.0),
    default=None,
    help="Sampling temperature override (default: env or provider default).",
)
@click.option(
    "--reasoning-effort",
    default=None,
    help="Reasoning effort override for supported models.",
)
@click.option(
    "--max-iterations",
    type=click.IntRange(min=1),
    default=30,
    show_default=True,
    help="Agent tool-call iteration cap.",
)
@click.option(
    "--min-recall",
    type=click.FloatRange(0.0, 1.0),
    default=1.0,
    show_default=True,
    help="Minimum recall required for a passing case.",
)
@click.option(
    "--min-precision",
    type=click.FloatRange(0.0, 1.0),
    default=0.5,
    show_default=True,
    help="Minimum precision required for a passing case.",
)
@click.option(
    "--report",
    type=click.Path(path_type=Path, dir_okay=False),
    default=None,
    help="Write a JSON report to this path.",
)
@click.option(
    "--validate-only",
    is_flag=True,
    help="Validate the dataset and exit without calling an LLM.",
)
def cli(
    cases_dir: Path,
    case_patterns: tuple[str, ...],
    provider: str | None,
    model: str | None,
    temperature: float | None,
    reasoning_effort: str | None,
    max_iterations: int,
    min_recall: float,
    min_precision: float,
    report: Path | None,
    validate_only: bool,
) -> None:
    try:
        cases = discover_cases(cases_dir)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    cases = _select_cases(cases, case_patterns)
    if not cases:
        raise click.ClickException("No eval cases matched the requested filters.")

    errors = validate_dataset(cases)
    if errors:
        for error in errors:
            click.echo(error, err=True)
        raise click.ClickException("Eval dataset validation failed.")

    if validate_only:
        click.echo(f"Validated {len(cases)} eval case(s) successfully.")
        return

    try:
        load_dotenv()
        llm = create_llm(
            provider=provider,
            model=model,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
        )
    except (RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    results = run_cases(cases, llm, max_iterations=max_iterations)
    for result in results:
        if result.error is not None or result.score is None:
            click.echo(f"{result.case.name:<40} ERROR  {result.error}")
            continue
        metrics = result.score.metrics
        passed = is_passing(result.score, min_recall, min_precision)
        status = "PASS" if passed else "FAIL"
        click.echo(
            f"{result.case.name:<40} {status}  "
            f"P={metrics.precision:.2f} R={metrics.recall:.2f} F1={metrics.f1:.2f} "
            f"(tp={metrics.tp} fp={metrics.fp} fn={metrics.fn})"
        )
        if not passed:
            if result.score.missed_issue_ids:
                click.echo(
                    f"  missed: {', '.join(result.score.missed_issue_ids)}"
                )
            if result.score.false_positive_comment_indices:
                click.echo(
                    "  extra comments: "
                    f"{len(result.score.false_positive_comment_indices)}"
                )

    payload = build_report(results, min_recall, min_precision)
    aggregate = payload["aggregate"]
    click.echo()
    click.echo(
        f"Cases: {aggregate['cases']} | Passed: {aggregate['passed']} | "
        f"Errors: {aggregate['errors']}"
    )
    click.echo(
        f"Aggregate: P={aggregate['precision']:.2f} "
        f"R={aggregate['recall']:.2f} F1={aggregate['f1']:.2f} "
        f"(tp={aggregate['tp']} fp={aggregate['fp']} fn={aggregate['fn']})"
    )

    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        click.echo(f"Report written to {report}")

    failed = aggregate["passed"] != aggregate["cases"]
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    cli()
