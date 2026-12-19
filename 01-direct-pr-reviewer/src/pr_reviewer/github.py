import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import requests

API_URL = "https://api.github.com"
_PER_PAGE = 100

# Extracts owner, repo and PR number from the path of a GitHub pull request URL.
# Example: https://github.com/PyGithub/PyGithub/pull/3663/files
#   -> owner="PyGithub", repo="PyGithub", number="3663"
_PR_PATH_RE = re.compile(
    r"""
    ^
    /([^/]+)        # owner: repository owner or organization
    /([^/]+)        # repo: repository name
    /pull/(\d+)     # number: pull request number
    (?:/.*)?        # optional trailing path, e.g. /files or /commits
    $
    """,
    re.VERBOSE,
)


@dataclass(frozen=True)
class PRRef:
    owner: str
    repo: str
    number: int


@dataclass(frozen=True)
class PullRequestFile:
    filename: str
    status: str
    additions: int
    deletions: int
    patch: str | None = None


@dataclass(frozen=True)
class PullRequest:
    number: int
    title: str
    body: str | None
    author: str
    base_ref: str
    base_sha: str
    head_ref: str
    head_sha: str
    additions: int
    deletions: int
    changed_files: int
    files: tuple[PullRequestFile, ...]


def parse_pr_url(url: str) -> PRRef:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in {
        "github.com",
        "www.github.com",
    }:
        raise ValueError(f"Not a GitHub PR URL: {url}")

    match = _PR_PATH_RE.match(parsed.path)
    if not match:
        raise ValueError(f"Not a GitHub PR URL: {url}")

    owner, repo, number = match.groups()
    return PRRef(owner=owner, repo=repo, number=int(number))


def _headers(accept: str) -> dict[str, str]:
    headers = {"Accept": accept}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get(url: str, accept: str) -> requests.Response:
    try:
        response = requests.get(url, headers=_headers(accept), timeout=30)
        response.raise_for_status()
    except requests.HTTPError as exc:
        response = exc.response
        detail = response.text if response is not None else str(exc)
        if response is not None:
            try:
                detail = response.json().get("message", detail)
            except ValueError:
                pass
        status = response.status_code if response is not None else "?"
        raise RuntimeError(f"GitHub API error ({status}): {detail}") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach GitHub API: {exc}") from exc
    return response


def request_json(url: str, accept: str = "application/vnd.github+json") -> Any:
    return _get(url, accept).json()


def request_text(url: str, accept: str = "application/vnd.github.raw+json") -> str:
    return _get(url, accept).content.decode("utf-8", errors="replace")


def fetch_pr_changes(ref: PRRef) -> PullRequest:
    pr_url = f"{API_URL}/repos/{ref.owner}/{ref.repo}/pulls/{ref.number}"
    pr_data: dict[str, Any] = request_json(pr_url)

    raw_files: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = request_json(f"{pr_url}/files?per_page={_PER_PAGE}&page={page}")
        raw_files.extend(batch)
        if len(batch) < _PER_PAGE:
            break
        page += 1

    files = tuple(
        PullRequestFile(
            filename=file.get("filename", "<unknown>"),
            status=file.get("status", "unknown"),
            additions=file.get("additions", 0),
            deletions=file.get("deletions", 0),
            patch=file.get("patch"),
        )
        for file in raw_files
    )

    base = pr_data.get("base") or {}
    head = pr_data.get("head") or {}

    return PullRequest(
        number=pr_data["number"],
        title=pr_data.get("title", ""),
        body=pr_data.get("body"),
        author=(pr_data.get("user") or {}).get("login", "unknown"),
        base_ref=base.get("ref", "?"),
        base_sha=base.get("sha", ""),
        head_ref=head.get("ref", "?"),
        head_sha=head.get("sha", ""),
        additions=pr_data.get("additions", 0),
        deletions=pr_data.get("deletions", 0),
        changed_files=pr_data.get("changed_files", len(files)),
        files=files,
    )
