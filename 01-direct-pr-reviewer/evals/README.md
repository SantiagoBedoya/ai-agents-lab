# PR Reviewer Evals

Offline evaluation harness for `pr_reviewer`. Cases run through the same agent
loop, prompt, `PRReview` schema, and diff validation as production, but all code
inspection tools read from the case's `repo/` snapshot instead of GitHub.

## Case layout

```
evals/cases/001-sql-injection/
├── repo/               # minimal repo snapshot at the PR head commit
├── pr.diff             # unified git diff for the PR
├── metadata.json       # title, description, and optional PR fields
└── expected.json       # seeded issues: file, line range, category
```

`metadata.json`:

```json
{
  "number": 1,
  "title": "Add user lookup helper",
  "description": "Adds a helper to fetch users by email.",
  "author": "eval-author",
  "base_ref": "main",
  "head_ref": "feature/user-lookup"
}
```

`expected.json`:

```json
{
  "issues": [
    {
      "id": "sql-injection",
      "file": "app/users.py",
      "line_range": [3, 4],
      "category": "security",
      "severity": "blocker",
      "description": "Interpolates email directly into SQL."
    }
  ]
}
```

`category` must be one of the review schema categories: `bug`, `security`,
`performance`, `tests`, or `style`. A case with zero seeded issues (for example
`013-clean-refactor`) is used as a false-positive control.

## Scoring

A predicted comment matches an expected issue when all three hold:

- same `file`
- `comment.line` falls within `line_range`
- same `category`

Matching is one-to-one (maximum bipartite matching). Metrics are standard
precision/recall/F1 with `tp`, `fp`, and `fn`. A clean case with no comments has
precision, recall, and F1 of 1.0; any comment on a clean case is a false positive.
A case passes when `recall >= --min-recall` (default `1.0`) and
`precision >= --min-precision` (default `0.5`).

## Running

Validate the dataset without calling an LLM:

```bash
uv run python -m evals --validate-only
```

Run all cases (uses the same LLM configuration as the CLI, e.g. `OPENAI_API_KEY`,
`OPENAI_MODEL`, `LLM_PROVIDER`):

```bash
uv run python -m evals --report evals/report.json
```

Run selected cases:

```bash
uv run python -m evals --case 001 --case '00[348]-*'
```

For reproducible runs, override sampling:
`--temperature 0 --reasoning-effort low`. Other options: `--provider`,
`--model`, `--max-iterations`, `--min-recall`, `--min-precision`.

## Dataset

| Case | Language | Seeded issue |
| --- | --- | --- |
| `001-sql-injection` | Python | SQL injection via f-string query |
| `002-off-by-one-pagination` | Python | One-based pagination still multiplies by `page` |
| `003-n-plus-one-query` | Python | Customer loader called per order in loop |
| `004-missing-auth-check` | Python | DELETE route missing `@require_admin` |
| `005-null-dereference` | TypeScript | Optional profile dereferenced without guard |
| `006-race-condition-cache` | Python | Unsynchronized hit counter with unused lock |
| `007-path-traversal` | JavaScript | Upload filename joined without traversal check |
| `008-missing-tests` | Python | Discount tiers added without tests |
| `009-swallowed-exception` | Python | Broad `except Exception` returns `{}` |
| `010-insecure-random-token` | Python | Reset token uses `random` instead of `secrets` |
| `011-unbounded-cache` | JavaScript | Removed eviction bound; cache grows unbounded |
| `012-duplicate-validation` | Python | Duplicates existing email validator |
| `013-clean-refactor` | Python | Clean control, zero seeded issues |
