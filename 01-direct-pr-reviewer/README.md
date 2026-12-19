# PR Reviewer

Command-line tool that reviews GitHub Pull Requests using an LLM agent with access to code inspection tools. It reads the PR diff, decides what context it needs, queries files/repository/CI, and returns a structured review with a summary, verdict, and actionable comments.

## Requirements

- Python `>= 3.15`
- [`uv`](https://docs.astral.sh/uv/)
- OpenAI token (`OPENAI_API_KEY`)
- GitHub token (`GITHUB_TOKEN`) optional for public repos; required for `search_code` and to avoid low API rate limits

## Installation

```bash
uv sync
```

## Configuration

The CLI loads environment variables from `.env` via `python-dotenv`:

| Variable | Description | Default |
| --- | --- | --- |
| `OPENAI_API_KEY` | OpenAI API key | — |
| `OPENAI_MODEL` | Model to use | `gpt-4o-mini` |
| `LLM_PROVIDER` | LLM provider | `openai` |
| `LLM_TEMPERATURE` | Sampling temperature | `0.0` |
| `LLM_REASONING_EFFORT` | Reasoning effort for supported models | — |
| `GITHUB_TOKEN` | GitHub API token | — |

## Usage

```bash
uv run pr_reviewer https://github.com/owner/repo/pull/123
```

It also works as a module:

```bash
uv run python -m pr_reviewer https://github.com/owner/repo/pull/123
```

The command prints:

- PR title, author, and stats
- `summary`: PR overview and overall assessment
- `verdict`: `approve`, `request_changes`, or `comment`
- `comments`: list of findings with `file`, `line`, `severity`, `category`, `message`, and optional `suggestion`

Valid categories: `bug`, `security`, `performance`, `tests`, `style`.
Severities: `blocker`, `warning`, `nit`.

Comments pointing to files or lines outside the diff are dropped with a warning before the result is printed.

## Architecture

```text
src/pr_reviewer/
├── cli.py          # Click entrypoint: parse URL, fetch PR, run agent, print review
├── github.py       # GitHub REST client and PullRequest/PullRequestFile/PRRef models
├── prompts.py      # System prompt and prompt assembly with files and diffs
├── agent.py        # Tool-calling loop, argument validation, and finalization
├── llm.py          # Provider-agnostic LLM interface and create_llm factory
├── providers/
│   └── openai.py   # OpenAI implementation of the LLM interface
├── schemas.py      # Pydantic review models (PRReview, ReviewComment)
├── validation.py   # Filters comments outside the PR diff
└── tools/          # Tools available to the agent
```

Agent tools:

| Tool | Purpose |
| --- | --- |
| `read_full_file` | Read an entire file at the PR head commit |
| `read_file` | Read a line range (max 400 lines per call) |
| `get_pr_diff` | Get the full diff or a specific file's diff |
| `search_code` | Search repository code for symbols/usages (requires `GITHUB_TOKEN`) |
| `get_existing_review_comments` | View existing PR comments and reviews |
| `get_ci_checks` | Check CI runs and statuses for the head commit |
| `get_pr_metadata` | Fetch PR metadata and commits |

## Evals

The project includes an offline evaluation harness in `evals/` with 13 PR cases (12 with seeded issues and 1 clean control). It reuses the production agent loop, prompt, and schemas, but tools read from a local `repo/` snapshot instead of GitHub.

```bash
uv run python -m evals --validate-only
uv run python -m evals --temperature 0 --report evals/report.json
uv run python -m evals --case 001 --case '00[348]-*'
```

Each case follows this layout:

```text
evals/cases/001-sql-injection/
├── repo/               # minimal repo snapshot at the PR head commit
├── pr.diff             # unified PR diff
├── metadata.json       # PR title, description, and metadata
└── expected.json       # seeded issues: file, line_range, category
```

Scoring compares predicted comments against `expected.json` by file, line within range, and category, reporting `tp`, `fp`, `fn`, Precision, Recall, and F1. See `evals/README.md` for full details.

## Tests

```bash
uv run python -m unittest discover -s tests -v
```
