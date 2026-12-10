"""Credential-agnostic GitHub API client contract for Bootstrap execution.

Bootstrap planners consume an injected client. Authentication and token custody
belong to the caller (for example, the Gateway App adapter). The optional CLI
adapter is for explicit local maintainer use only.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json
import re
import subprocess
from typing import Any, Iterator, Protocol


class GitHubApiClient(Protocol):
    """Minimal transport contract required by the Bootstrap GitHub engine."""

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        ...

    def rest(self, method: str, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        ...


_ACTIVE_CLIENT: ContextVar[GitHubApiClient | None] = ContextVar("bootstrap_github_api_client", default=None)


@contextmanager
def use_github_api_client(client: GitHubApiClient) -> Iterator[GitHubApiClient]:
    """Bind one caller-owned client for the current execution context."""
    if client is None or not callable(getattr(client, "graphql", None)) or not callable(getattr(client, "rest", None)):
        raise TypeError("github_api_client must implement graphql() and rest()")
    token = _ACTIVE_CLIENT.set(client)
    try:
        yield client
    finally:
        _ACTIVE_CLIENT.reset(token)


def current_github_api_client() -> GitHubApiClient:
    client = _ACTIVE_CLIENT.get()
    if client is None:
        raise RuntimeError(
            "No GitHub API client was injected. Gateway callers must inject their App-backed client; "
            "local maintainers must explicitly select --client cli."
        )
    return client


def _safe_diagnostic(stdout: str, stderr: str) -> str:
    try:
        payload = json.loads(stdout) if stdout.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if isinstance(errors, list) and errors:
        detail = "; ".join(
            str(item.get("message", "GitHub API error"))
            for item in errors if isinstance(item, dict)
        )
    else:
        detail = " ".join(part.strip() for part in (stderr, stdout) if part.strip())
    detail = re.sub(r"(?i)(authorization\s*:\s*bearer\s+)\S+", r"\1[REDACTED]", detail)
    detail = re.sub(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b", "[REDACTED]", detail)
    detail = re.sub(r"(?i)\b(token|password|secret)(\s*[=:]\s*)[^\s,;]+", r"\1\2[REDACTED]", detail)
    return detail[:1200] or "GitHub CLI returned no diagnostic"


class CliGitHubApiClient:
    """Explicit local-maintainer transport; never selected implicitly by Bootstrap."""

    _ALLOWED_POST = re.compile(
        r"^repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:git/(?:blobs|trees|commits|refs)|pulls)$"
    )
    _ALLOWED_GET = re.compile(r"^repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:releases|tags)(?:\?per_page=100)?$")

    def __init__(self, executable: str = "gh") -> None:
        self.executable = executable

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps({"query": query, "variables": variables}, separators=(",", ":"))
        result = subprocess.run(
            [self.executable, "api", "graphql", "--input", "-"],
            input=payload, capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise RuntimeError(
                f"GitHub GraphQL request failed (exit {result.returncode}): "
                f"{_safe_diagnostic(result.stdout, result.stderr)}"
            )
        try:
            response = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("GitHub GraphQL returned invalid JSON") from exc
        if not isinstance(response, dict) or response.get("errors"):
            raise RuntimeError(f"GitHub GraphQL rejected the operation: {_safe_diagnostic(result.stdout, result.stderr)}")
        data = response.get("data")
        if not isinstance(data, dict):
            raise RuntimeError("GitHub GraphQL response has no data object")
        return data

    def rest(self, method: str, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if method == "GET" and self._ALLOWED_GET.fullmatch(endpoint):
            command = [self.executable, "api", endpoint]
            body = None
        elif method == "POST" and self._ALLOWED_POST.fullmatch(endpoint):
            command = [self.executable, "api", endpoint, "--method", method, "--input", "-"]
            body = json.dumps(payload or {}, separators=(",", ":"))
        else:
            raise ValueError("CLI REST adapter permits only reviewed release/tag reads and Git Database/pull-request POST routes")
        result = subprocess.run(command, input=body, capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(
                f"GitHub REST {method} {endpoint} failed: {_safe_diagnostic(result.stdout, result.stderr)}"
            )
        try:
            response = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError as exc:
            raise RuntimeError("GitHub REST returned invalid JSON") from exc
        if not isinstance(response, (dict, list)):
            raise RuntimeError("GitHub REST returned no JSON object or list")
        return response
