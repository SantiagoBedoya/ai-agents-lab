import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, get_args

from pr_reviewer.github import PullRequest, PullRequestFile
from pr_reviewer.schemas import Category, Severity
from pr_reviewer.validation import diff_line_numbers

DEFAULT_CASES_DIR = Path(__file__).resolve().parent / "cases"

_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")
_VALID_CATEGORIES = set(get_args(Category))
_VALID_SEVERITIES = set(get_args(Severity))


@dataclass(frozen=True)
class ExpectedIssue:
    id: str
    file: str
    line_start: int
    line_end: int
    category: str
    severity: str | None = None
    description: str = ""


@dataclass(frozen=True)
class EvalCase:
    name: str
    directory: Path
    repo_root: Path
    metadata: dict[str, Any]
    expected: tuple[ExpectedIssue, ...]
    pull_request: PullRequest


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Missing file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def parse_diff(diff_text: str) -> tuple[PullRequestFile, ...]:
    sections: list[list[str]] = []
    current: list[str] | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            if current is not None:
                sections.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        sections.append(current)

    files: list[PullRequestFile] = []
    for section in sections:
        match = _DIFF_FILE_RE.match(section[0])
        if not match:
            raise ValueError(f"Malformed diff header: {section[0]}")
        old_path, new_path = match.groups()
        status = "modified"
        filename = new_path
        for line in section[1:]:
            if line.startswith("new file mode"):
                status = "added"
            elif line.startswith("deleted file mode"):
                status = "deleted"
                filename = old_path
            elif line.startswith("rename from "):
                status = "renamed"

        hunk_index = next(
            (index for index, line in enumerate(section) if line.startswith("@@")),
            None,
        )
        if hunk_index is None:
            files.append(
                PullRequestFile(
                    filename=filename,
                    status=status,
                    additions=0,
                    deletions=0,
                    patch=None,
                )
            )
            continue

        patch = "\n".join(section[hunk_index:])
        additions = sum(
            1 for line in section[hunk_index:] if line.startswith("+")
        )
        deletions = sum(
            1 for line in section[hunk_index:] if line.startswith("-")
        )
        files.append(
            PullRequestFile(
                filename=filename,
                status=status,
                additions=additions,
                deletions=deletions,
                patch=patch,
            )
        )
    return tuple(files)


def _parse_expected(data: Any, source: Path) -> tuple[ExpectedIssue, ...]:
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        raise ValueError(f"{source}: expected an object with an 'issues' list")

    issues: list[ExpectedIssue] = []
    seen_ids: set[str] = set()
    for raw in data["issues"]:
        if not isinstance(raw, dict):
            raise ValueError(f"{source}: each issue must be an object")
        issue_id = raw.get("id")
        file = raw.get("file")
        line_range = raw.get("line_range")
        category = raw.get("category")
        severity = raw.get("severity")
        description = raw.get("description", "")

        if not isinstance(issue_id, str) or not issue_id.strip():
            raise ValueError(f"{source}: issue id must be a non-empty string")
        if issue_id in seen_ids:
            raise ValueError(f"{source}: duplicate issue id {issue_id!r}")
        seen_ids.add(issue_id)
        if not isinstance(file, str) or not file.strip():
            raise ValueError(f"{source}: issue {issue_id!r} file must be a string")
        if (
            not isinstance(line_range, list)
            or len(line_range) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in line_range)
        ):
            raise ValueError(
                f"{source}: issue {issue_id!r} line_range must be [start, end]"
            )
        start, end = line_range
        if start < 1 or end < start:
            raise ValueError(
                f"{source}: issue {issue_id!r} has invalid line_range {line_range}"
            )
        if category not in _VALID_CATEGORIES:
            raise ValueError(
                f"{source}: issue {issue_id!r} has unknown category {category!r}"
            )
        if severity is not None and severity not in _VALID_SEVERITIES:
            raise ValueError(
                f"{source}: issue {issue_id!r} has unknown severity {severity!r}"
            )
        if not isinstance(description, str):
            raise ValueError(
                f"{source}: issue {issue_id!r} description must be a string"
            )

        issues.append(
            ExpectedIssue(
                id=issue_id,
                file=file,
                line_start=start,
                line_end=end,
                category=category,
                severity=severity,
                description=description,
            )
        )
    return tuple(issues)


def load_case(case_dir: Path) -> EvalCase:
    case_dir = case_dir.resolve()
    metadata = _read_json(case_dir / "metadata.json")
    if not isinstance(metadata, dict):
        raise ValueError(f"{case_dir}: metadata.json must contain an object")
    title = metadata.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"{case_dir}: metadata.title must be a non-empty string")
    description = metadata.get("description", "")
    if not isinstance(description, str):
        raise ValueError(f"{case_dir}: metadata.description must be a string")

    diff_path = case_dir / "pr.diff"
    try:
        diff_text = diff_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ValueError(f"Missing file: {diff_path}") from exc
    files = parse_diff(diff_text)
    if not files:
        raise ValueError(f"{case_dir}: pr.diff contains no file diffs")

    expected = _parse_expected(_read_json(case_dir / "expected.json"), case_dir)
    metadata = {**metadata, "description": description}

    number = metadata.get("number", 0)
    if isinstance(number, bool) or not isinstance(number, int):
        raise ValueError(f"{case_dir}: metadata.number must be an integer")

    pull_request = PullRequest(
        number=number,
        title=title,
        body=description or None,
        author=str(metadata.get("author", "unknown")),
        base_ref=str(metadata.get("base_ref", "main")),
        base_sha=str(metadata.get("base_sha", "")),
        head_ref=str(metadata.get("head_ref", "feature")),
        head_sha=str(metadata.get("head_sha", "eval-head")),
        additions=sum(file.additions for file in files),
        deletions=sum(file.deletions for file in files),
        changed_files=len(files),
        files=files,
    )
    return EvalCase(
        name=case_dir.name,
        directory=case_dir,
        repo_root=case_dir / "repo",
        metadata=metadata,
        expected=expected,
        pull_request=pull_request,
    )


def discover_cases(cases_dir: Path = DEFAULT_CASES_DIR) -> list[EvalCase]:
    cases_dir = cases_dir.resolve()
    if not cases_dir.is_dir():
        raise ValueError(f"Cases directory not found: {cases_dir}")
    case_dirs = sorted(
        child
        for child in cases_dir.iterdir()
        if child.is_dir() and (child / "metadata.json").is_file()
    )
    return [load_case(child) for child in case_dirs]


def validate_case(case: EvalCase) -> list[str]:
    errors: list[str] = []
    if not case.repo_root.is_dir():
        errors.append(f"{case.name}: missing repo snapshot at {case.repo_root}")

    files_by_name = {file.filename: file for file in case.pull_request.files}
    for file in case.pull_request.files:
        if file.status == "deleted":
            continue
        if not (case.repo_root / file.filename).is_file():
            errors.append(
                f"{case.name}: changed file {file.filename!r} is missing from repo/"
            )

    for issue in case.expected:
        file = files_by_name.get(issue.file)
        if file is None:
            errors.append(
                f"{case.name}: expected issue {issue.id!r} references "
                f"{issue.file!r}, which is not in pr.diff"
            )
            continue
        repo_file = case.repo_root / issue.file
        if repo_file.is_file():
            line_count = len(repo_file.read_text(encoding="utf-8").splitlines())
            if issue.line_end > line_count:
                errors.append(
                    f"{case.name}: issue {issue.id!r} line_range "
                    f"{[issue.line_start, issue.line_end]} exceeds "
                    f"{issue.file} ({line_count} lines)"
                )
        valid_lines = diff_line_numbers(file.patch)
        if valid_lines is None:
            errors.append(
                f"{case.name}: issue {issue.id!r} file has no parsable diff patch"
            )
            continue
        expected_lines = set(range(issue.line_start, issue.line_end + 1))
        if not expected_lines & valid_lines:
            errors.append(
                f"{case.name}: issue {issue.id!r} line_range "
                f"{[issue.line_start, issue.line_end]} has no lines present in the diff"
            )
    return errors


def validate_dataset(cases: list[EvalCase]) -> list[str]:
    errors: list[str] = []
    for case in cases:
        errors.extend(validate_case(case))
    return errors
