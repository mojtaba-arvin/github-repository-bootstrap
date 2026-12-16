"""Bounded GitHub API clients for local and destination-workflow execution.

Bootstrap owns transport adapters, but never creates or stores credentials.
Destination workflows use their short-lived GITHUB_TOKEN; local maintainers
must explicitly choose the GitHub CLI adapter with --client cli.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import re
import subprocess
from typing import Any, Iterator, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class GitHubApiClient(Protocol):
    """Minimal transport contract required by the Bootstrap GitHub engine."""

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        ...

    def rest(self, method: str, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        ...


_ACTIVE_CLIENT: ContextVar[GitHubApiClient | None] = ContextVar("bootstrap_github_api_client", default=None)


@contextmanager
def use_github_api_client(client: GitHubApiClient) -> Iterator[GitHubApiClient]:
    """Bind one caller-owned client for compatibility with direct integrations."""
    if client is None or not callable(getattr(client, "graphql", None)) or not callable(getattr(client, "rest", None)):
        raise TypeError("github_api_client must implement graphql() and rest()")
    token = _ACTIVE_CLIENT.set(client)
    try:
        yield client
    finally:
        _ACTIVE_CLIENT.reset(token)


def _safe_diagnostic(stdout: str, stderr: str) -> str:
    """Return bounded error details without exposing raw GitHub response bodies."""
    try:
        payload = json.loads(stdout) if stdout.strip() else {}
    except json.JSONDecodeError:
        payload = None

    if isinstance(payload, dict):
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            detail = "; ".join(
                str(item.get("message", "GitHub API request failed"))
                for item in errors if isinstance(item, dict)
            )
        elif isinstance(payload.get("message"), str) and payload["message"].strip():
            detail = payload["message"].strip()
        else:
            detail = "GitHub API request failed"
    else:
        detail = "GitHub API request failed"

    status = re.search(
        r"\bHTTP\s+(401|403|404|409|422|429)\b(?:\s*:\s*[A-Za-z][A-Za-z ]{0,80})?",
        f"{stderr} {stdout}",
    )
    if status and status.group(0) not in detail:
        detail = f"{status.group(0)}: {detail}"

    raw_diagnostics = f"{stderr} {stdout}"
    sensitive = re.search(
        r"(?i)authorization\s*:\s*bearer\s+\S+|\bgh[pousr]_[A-Za-z0-9_]{20,}\b|\b(token|password|secret)\s*[=:]\s*\S+",
        raw_diagnostics,
    )
    if sensitive and "[REDACTED]" not in detail:
        detail = f"{detail} [REDACTED]"

    detail = re.sub(r"(?i)(authorization\s*:\s*bearer\s+)\S+", r"\1[REDACTED]", detail)
    detail = re.sub(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b", "[REDACTED]", detail)
    detail = re.sub(r"(?i)\b(token|password|secret)(\s*[=:]\s*)[^\s,;]+", r"\1\2[REDACTED]", detail)
    return detail[:1200] or "GitHub API request failed"

class GitHubTokenApiClient:
    """Destination-native transport authenticated by GITHUB_TOKEN or legacy GH_TOKEN."""

    API_ROOT = "https://api.github.com"
    _ALLOWED_POST = re.compile(
        r"^repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:git/(?:blobs|trees|commits|refs)|pulls)$"
    )
    _ALLOWED_GET = re.compile(
        r"^repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:releases|tags|compare/[0-9a-f]{40}\.\.\.[0-9a-f]{40}|rulesets(?:/[0-9]+)?)(?:\?per_page=100)?$"
    )
    _ALLOWED_PATCH = re.compile(
        r"^repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/git/refs/heads/[A-Za-z0-9._/-]+$"
    )

    def __init__(self, token: str | None = None, *, timeout: int = 30) -> None:
        self.token = token if token is not None else (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN", ""))
        self.timeout = timeout
        if not isinstance(self.token, str) or not self.token.strip():
            raise RuntimeError("GITHUB_TOKEN or GH_TOKEN is required for destination-workflow execution")

    def _request(
        self, url: str, payload: dict[str, Any] | None = None, *, method: str | None = None
    ) -> Any:
        body = json.dumps(payload or {}, separators=(",", ":")).encode("utf-8") if payload is not None else None
        request = Request(
            url,
            data=body,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                **({"Content-Type": "application/json"} if body is not None else {}),
            },
            method=method or ("POST" if body is not None else "GET"),
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            detail = _safe_diagnostic(raw, f"HTTP {exc.code}: {exc.reason}").replace(self.token, "[REDACTED]")
            raise RuntimeError(f"GitHub API HTTP {exc.code}: {detail}") from None
        except URLError as exc:
            raise RuntimeError(f"GitHub API connection failed: {_safe_diagnostic('', str(exc.reason))}") from None
        try:
            result = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            raise RuntimeError("GitHub API returned invalid JSON") from exc
        if not isinstance(result, (dict, list)):
            raise RuntimeError("GitHub API returned no JSON object or list")
        return result

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        result = self._request(
            f"{self.API_ROOT}/graphql",
            {"query": query, "variables": variables},
        )
        if not isinstance(result, dict):
            raise RuntimeError("GitHub GraphQL returned no data object")
        if result.get("errors"):
            raise RuntimeError(f"GitHub GraphQL rejected the operation: {_safe_diagnostic(json.dumps(result), '')}")
        data = result.get("data")
        if not isinstance(data, dict):
            raise RuntimeError("GitHub GraphQL response has no data object")
        return data

    def rest(self, method: str, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        if method == "POST" and self._ALLOWED_POST.fullmatch(endpoint):
            return self._request(f"{self.API_ROOT}/{endpoint}", payload or {})
        if method == "GET" and payload is None and self._ALLOWED_GET.fullmatch(endpoint):
            return self._request(f"{self.API_ROOT}/{endpoint}")
        if (
            method == "PATCH"
            and self._ALLOWED_PATCH.fullmatch(endpoint)
            and isinstance(payload, dict)
            and set(payload) == {"sha", "force"}
            and isinstance(payload.get("sha"), str)
            and re.fullmatch(r"[0-9a-f]{40}", payload["sha"])
            and payload.get("force") is False
        ):
            return self._request(f"{self.API_ROOT}/{endpoint}", payload, method="PATCH")
        raise ValueError("GITHUB_TOKEN REST adapter permits only reviewed release/compare reads, Git Database/pull-request writes, and fast-forward ref updates")


class CliGitHubApiClient:
    """Explicit local-maintainer transport; never selected implicitly."""

    _ALLOWED_POST = GitHubTokenApiClient._ALLOWED_POST
    _ALLOWED_GET = GitHubTokenApiClient._ALLOWED_GET
    _ALLOWED_PATCH = GitHubTokenApiClient._ALLOWED_PATCH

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

    def rest(self, method: str, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        if method == "GET" and payload is None and self._ALLOWED_GET.fullmatch(endpoint):
            command = [self.executable, "api", endpoint]
            body = None
        elif method == "POST" and self._ALLOWED_POST.fullmatch(endpoint):
            command = [self.executable, "api", endpoint, "--method", method, "--input", "-"]
            body = json.dumps(payload or {}, separators=(",", ":"))
        elif (
            method == "PATCH"
            and self._ALLOWED_PATCH.fullmatch(endpoint)
            and isinstance(payload, dict)
            and set(payload) == {"sha", "force"}
            and isinstance(payload.get("sha"), str)
            and re.fullmatch(r"[0-9a-f]{40}", payload["sha"])
            and payload.get("force") is False
        ):
            command = [self.executable, "api", endpoint, "--method", method, "--input", "-"]
            body = json.dumps(payload, separators=(",", ":"))
        else:
            raise ValueError("CLI REST adapter permits only reviewed release/compare reads, Git Database/pull-request writes, and fast-forward ref updates")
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


def current_github_api_client() -> GitHubApiClient:
    client = _ACTIVE_CLIENT.get()
    if client is not None:
        return client
    # Destination Actions expose the short-lived token as GITHUB_TOKEN; older
    # installed workflows may expose the same scoped token as GH_TOKEN.
    # No Gateway-specific object injection is required.
    return GitHubTokenApiClient()
