"""Versioned source selection for Bootstrap self-adoption.

A release tag is only a discovery handle. Execution is always pinned to the
full commit SHA resolved from the published release and bound to the candidate.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
import re
from typing import Any, Callable

from github_api_client import current_github_api_client

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def select_prior_release_source(
    releases: list[dict[str, Any]],
    tags: list[dict[str, Any]],
    candidate_sha: str,
    *,
    candidate_created_at: str,
    is_ancestor: Callable[[str, str], bool],
) -> dict[str, str]:
    """Select the newest published release that is an ancestor of the candidate.

    The caller resolves the tag list to immutable commit SHAs and supplies an
    ancestry check. Moving refs and the candidate's own commit are never used
    as execution inputs.
    """
    if not isinstance(candidate_sha, str) or not SHA_RE.fullmatch(candidate_sha):
        raise ValueError("candidate revision must be a full lowercase immutable commit SHA")
    try:
        candidate_time = datetime.fromisoformat(candidate_created_at.replace("Z", "+00:00"))
        if candidate_time.tzinfo is None:
            raise ValueError("candidate commit timestamp must include a timezone")
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("candidate commit timestamp must be ISO-8601 with a timezone") from exc
    if not isinstance(releases, list) or not isinstance(tags, list):
        raise ValueError("GitHub release and tag inventories must be complete lists")

    tag_commits: dict[str, str] = {}
    for item in tags:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        commit_sha = (item.get("commit") or {}).get("sha")
        if isinstance(name, str) and isinstance(commit_sha, str) and SHA_RE.fullmatch(commit_sha):
            tag_commits[name] = commit_sha

    candidates = sorted(
        (
            item for item in releases
            if isinstance(item, dict)
            and item.get("draft") is False
            and item.get("immutable") is True
            and isinstance(item.get("published_at"), str)
            and item.get("published_at")
            and isinstance(item.get("tag_name"), str)
            and item.get("tag_name")
        ),
        key=lambda item: item["published_at"],
        reverse=True,
    )
    for release in candidates:
        tag_name = release["tag_name"]
        source_sha = tag_commits.get(tag_name)
        if not source_sha or source_sha == candidate_sha:
            continue
        try:
            published_time = datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if published_time.tzinfo is None or published_time > candidate_time:
            continue
        if not is_ancestor(source_sha, candidate_sha):
            continue
        return {
            "tag_name": tag_name,
            "source_commit": source_sha,
            "published_at": release["published_at"],
            "release_name": str(release.get("name") or tag_name),
            "release_url": str(release.get("html_url") or ""),
        }
    raise ValueError("NO_PRIOR_RELEASE_SOURCE: no published immutable release precedes the candidate commit")


def resolve_prior_release_source(
    repository: str,
    candidate_sha: str,
    *,
    candidate_created_at: str,
    is_ancestor: Callable[[str, str], bool],
) -> dict[str, str]:
    """Discover published releases through the injected client, then pin one SHA."""
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must use owner/name form")
    client = current_github_api_client()
    releases = client.rest("GET", f"repos/{repository}/releases?per_page=100")
    tags = client.rest("GET", f"repos/{repository}/tags?per_page=100")
    return select_prior_release_source(
        releases, tags, candidate_sha,
        candidate_created_at=candidate_created_at,
        is_ancestor=is_ancestor,
    )


def validate_self_adoption_base(source_sha: str, destination_base_sha: str, candidate_sha: str) -> None:
    """Require a distinct immutable prior release and exact destination/candidate snapshots.

    Prior-release ancestry is verified by resolve_prior_release_source before this
    validator is called. The destination may legitimately be ahead of that release:
    self-adoption writes only the manifest provenance record and preserves all
    managed file contents. Requiring source_sha == destination_base_sha incorrectly
    rejects every repository with commits made after its last published release.
    """
    for name, value in (("source", source_sha), ("destination base", destination_base_sha), ("candidate", candidate_sha)):
        if not isinstance(value, str) or not SHA_RE.fullmatch(value):
            raise ValueError(f"{name} revision must be a full lowercase immutable commit SHA")
    if source_sha == candidate_sha:
        raise ValueError("SELF_ADOPTION_SOURCE_IS_CANDIDATE: the candidate cannot be its own source")


def prepare_self_adoption_manifest(
    manifest: dict[str, Any],
    *,
    source_repository: str,
    release: dict[str, str],
    destination_base_sha: str,
    candidate_sha: str,
) -> dict[str, Any]:
    """Record self-adoption provenance without changing any managed path."""
    validate_self_adoption_base(release.get("source_commit", ""), destination_base_sha, candidate_sha)
    if not isinstance(source_repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source_repository):
        raise ValueError("source repository must use owner/name form")
    updated = copy.deepcopy(manifest)
    provenance = updated.setdefault("template_provenance", {})
    if not isinstance(provenance, dict):
        raise ValueError("template_provenance must be an object")
    provenance.update({
        "used": True,
        "status": "SELF_ADOPTED",
        "source_repository": source_repository,
        "source_commit": release["source_commit"],
        "source_release_tag": release["tag_name"],
        "source_release_published_at": release["published_at"],
        "destination_base_sha": destination_base_sha,
        "candidate_commit": candidate_sha,
    })
    applied = updated.setdefault("applied_state", {})
    if not isinstance(applied, dict):
        raise ValueError("applied_state must be an object")
    applied.update({
        "status": "APPLIED",
        "source_repository": source_repository,
        "source_commit": release["source_commit"],
        "destination_base_sha": destination_base_sha,
    })
    operations = applied.setdefault("operations", [])
    if not isinstance(operations, list):
        raise ValueError("applied_state.operations must be an array")
    distribution = updated.setdefault("template_distribution", {})
    if not isinstance(distribution, dict):
        raise ValueError("template_distribution must be an object")
    distribution.update({
        "source": "versioned-self-adoption",
        "status": "SELF_ADOPTED",
        "copy_model": "same-repository self-adoption through a reviewed manifest-only PR; managed file contents and modes are preserved",
    })
    return updated


def self_adoption_plan_digest(
    *,
    repository: str,
    release: dict[str, str],
    candidate_sha: str,
    destination_base_sha: str,
    manifest_bytes: bytes,
) -> str:
    """Bind the complete manifest-only self-adoption proposal to exact snapshots."""
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must use owner/name form")
    validate_self_adoption_base(release.get("source_commit", ""), destination_base_sha, candidate_sha)
    if not isinstance(manifest_bytes, bytes):
        raise ValueError("updated manifest bytes are required")
    document = {
        "schema_version": 1,
        "mode": "versioned-self-adoption",
        "repository": repository,
        "source_release_tag": release["tag_name"],
        "source_release_published_at": release["published_at"],
        "source_commit": release["source_commit"],
        "candidate_commit": candidate_sha,
        "destination_base_sha": destination_base_sha,
        "changed_paths": ["bootstrap-manifest.json"],
        "file_operations": [],
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    }
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_self_adoption_apply(
    expected_plan_digest: str | None,
    expected_destination_base_sha: str | None,
    actual_plan_digest: str,
    actual_destination_base_sha: str,
) -> None:
    """Require Apply to match the exact read-only Preview result."""
    if not isinstance(expected_plan_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_plan_digest):
        raise ValueError("SELF_ADOPTION_PREVIEW_REQUIRED: Apply requires the exact Preview plan digest")
    if not isinstance(expected_destination_base_sha, str) or not SHA_RE.fullmatch(expected_destination_base_sha):
        raise ValueError("SELF_ADOPTION_PREVIEW_REQUIRED: Apply requires the exact Preview destination base SHA")
    if expected_destination_base_sha != actual_destination_base_sha:
        raise ValueError("SELF_ADOPTION_STALE_BASE: destination base changed after Preview")
    if expected_plan_digest != actual_plan_digest:
        raise ValueError("SELF_ADOPTION_STALE_PLAN: recomputed plan differs from the reviewed Preview")
