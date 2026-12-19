import click

from .agent import run_agent_loop
from .github import fetch_pr_changes, parse_pr_url
from .llm import create_llm
from .prompts import build_review_messages
from .schemas import PRReview
from .tools import ToolContext, build_tools, tool_handlers, tool_schemas
from .validation import sanitize_review


@click.command()
@click.argument("pr_url")
def cli(pr_url: str) -> None:
    try:
        ref = parse_pr_url(pr_url)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="PR_URL") from exc

    try:
        pull_request = fetch_pr_changes(ref)
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(
        f"PR #{pull_request.number}: {pull_request.title} ({pull_request.author})"
    )
    click.echo(
        f"Changes: +{pull_request.additions} -{pull_request.deletions} "
        f"across {pull_request.changed_files} files"
    )

    try:
        messages = build_review_messages(pull_request)
        tools = build_tools(ToolContext(ref=ref, pull_request=pull_request))
        raw_review = run_agent_loop(
            messages,
            tools=tool_schemas(tools),
            tool_handlers=tool_handlers(tools),
            llm=create_llm(),
            response_schema=PRReview,
        )
        review = PRReview.model_validate_json(raw_review)
        review, warnings = sanitize_review(review, pull_request)
    except (RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    for warning in warnings:
        click.echo(f"Warning: {warning}", err=True)

    click.echo()
    click.echo(review.summary)
    click.echo(f"Verdict: {review.verdict}")

    for comment in review.comments:
        click.echo()
        click.echo(
            f"[{comment.severity}/{comment.category}] "
            f"{comment.file}:{comment.line}"
        )
        click.echo(f"  {comment.message}")
        if comment.suggestion:
            click.echo(f"  Suggestion: {comment.suggestion}")
