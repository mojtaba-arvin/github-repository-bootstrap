#!/usr/bin/env python3
"""Create a reviewable, idempotent PR for a planned legacy repository adoption."""
from __future__ import annotations

import base64
import copy
from hash_validation import HashValidationError, sha256
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

from adoption import (
    ADOPTION_EXCLUDED_PATHS,
    GATEWAY_CHILD_PATHS,
    GATEWAY_CHILD_CONTEXT_PATHS,
    load_gateway_source_contract,
    gateway_routing_block_from_child_result,
    attach_package_integrity,
    load_package_contract,
    validate_adoption_package,
    plan_adoption,
    plan_agents_guidance,
    path_ancestor_conflicts,
    select_adoption_manifest,
)
from adoption_contract import build_gateway_child_plan, combine_composite_plan, canonical_plan_document, plan_digest, select_gateway_capability_base
from preview_audit import finalize_preview
from template_update import branch_content_matches_plan, destination_head_is_current, validate_contract
from repository_access import (
    SHA_RE, api, graphql, create_pull_request_rest, repository_snapshot,
    graphql_commit, graphql_ref, graphql_tree_entries, graphql_blob_text,
    graphql_open_issues, graphql_open_pulls, graphql_pull, graphql_issue,
    decode_blob, tree_map, resolve_commit,
)
from source_checkout import decode_local_source_blob, local_source_tree_map, verify_source_checkout
from pending_actions import canonical_issue_branch, branch_type_for_issue_title


def adoption_branch_name(
    issue_number: int,
    source_commit: str,
    issue_title: str = "chore(bootstrap): adopt shared repository baseline",
) -> str:
    """Return one adoption ref; source revisions never create alternate names."""
    if type(issue_number) is not int or issue_number <= 0:
        raise ValueError("adoption issue number must be a positive integer")
    if not SHA_RE.fullmatch(source_commit):
        raise ValueError("adoption source commit must be a full lowercase SHA")
    return canonical_issue_branch(issue_number, branch_type_for_issue_title(issue_title))


def source_bundle(source_repository: str, source_commit: str, source_root: Path, profile: str):
    """Load and validate source contracts and selected files from the exact checkout commit."""
    try:
        source_snapshot = repository_snapshot(source_repository)
    except Exception as exc:
        raise SourceCheckoutError(
            "SOURCE_CHECKOUT_INVALID",
            "Bootstrap source repository metadata could not be verified during Apply",
        ) from exc
    source_default_branch = (source_snapshot.get("defaultBranchRef") or {}).get("name")
    if not isinstance(source_default_branch, str) or not source_default_branch:
        raise SourceCheckoutError(
            "SOURCE_DEFAULT_BRANCH_REF_MISSING",
            "Bootstrap source repository has no readable default branch during Apply",
        )
    verify_source_checkout(source_root, source_repository, source_commit, source_default_branch)
    resolve_commit(source_repository, source_commit)
    _tree_sha, entries = local_source_tree_map(source_root, source_commit)
    cache: dict[str, bytes] = {}

    def read_json(path: str) -> dict[str, Any]:
        entry = entries.get(path)
        if entry is None:
            raise ValueError(f"required Bootstrap source contract file is missing: {path}")
        try:
            return json.loads(decode_local_source_blob(source_root, entry, cache))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Bootstrap source contract file is invalid JSON: {path}") from exc

    manifest = read_json("bootstrap-manifest.json")
    schema = read_json("bootstrap-manifest.schema.json")
    matrix = read_json("component-compatibility.json")
    matrix_schema = read_json("component-compatibility.schema.json")
    validate_contract(manifest, schema, matrix, matrix_schema, source_repository)
    selected = select_adoption_manifest(manifest, profile)

    files: dict[str, bytes] = {}
    modes: dict[str, str] = {}
    for path, item in sorted(selected["desired_state"]["managed_paths"].items()):
        if item.get("owner") != "bootstrap-managed":
            continue
        source_path = item.get("source_path", path)
        entry = entries.get(source_path)
        if entry is None:
            raise ValueError(f"SOURCE_FILE_MISSING:{path}:source_path={source_path}")
        mode = entry.get("mode", "")
        if mode not in ("100644", "100755"):
            raise ValueError(f"SOURCE_MODE_UNSAFE:{path}:source_path={source_path}:mode={mode}")
        content = decode_local_source_blob(source_root, entry, cache)
        actual_digest = sha256(content, path)
        expected_digest = item.get("sha256")
        if actual_digest != expected_digest:
            raise ValueError(
                f"SOURCE_DIGEST_MISMATCH:{path}:expected={expected_digest}:actual={actual_digest}"
            )
        files[source_path] = content
        modes[source_path] = mode
        reconciliation = item.get("reconciliation")
        if reconciliation is not None:
            base_source_path = reconciliation.get("base_source_path") if isinstance(reconciliation, dict) else None
            if not isinstance(base_source_path, str) or not base_source_path or ".." in base_source_path.split("/"):
                raise ValueError(f"invalid reconciliation base path for {path}")
            base_entry = entries.get(base_source_path)
            if base_entry is None or base_entry.get("mode") not in ("100644", "100755"):
                raise ValueError(f"reconciliation base is missing or unsafe for {path}")
            base_content = decode_local_source_blob(source_root, base_entry, cache)
            if sha256(base_content, path) != reconciliation.get("base_sha256"):
                raise ValueError(f"reconciliation base digest mismatch for {path}")
            files[base_source_path] = base_content
    return manifest, selected, schema, matrix, matrix_schema, files, modes


def _manifest_action_for_plan_action(action: str) -> str:
    """Map planner operations to the stable persisted manifest action vocabulary."""
    if action == "create":
        return "create"
    if action in ("replace", "reconcile_three_way", "reconcile_mode"):
        return "replace"
    raise ValueError(f"unsupported adoption plan action: {action}")


def _adopted_managed_path_entry(path: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    """Copy destination ownership metadata without losing a registered migration contract."""
    owner = entry.get("owner")
    if owner == "bootstrap-managed":
        managed_entry: dict[str, Any] = {
            "owner": "bootstrap-managed",
            "sha256": entry["sha256"],
            "source_path": entry.get("source_path", path),
        }
    elif owner in ("repository-owned", "owner-managed", "externally-managed"):
        managed_entry = {"owner": owner}
    else:
        return None
    if isinstance(entry.get("reconciliation"), dict):
        managed_entry["reconciliation"] = copy.deepcopy(entry["reconciliation"])
    return managed_entry


def build_adopted_manifest(
    *,
    source_manifest: dict[str, Any],
    selected_manifest: dict[str, Any],
    schema: dict[str, Any],
    matrix: dict[str, Any],
    matrix_schema: dict[str, Any],
    repository: str,
    default_branch: str,
    source_repository: str,
    source_commit: str,
    destination_base_sha: str,
    applied_files: list[dict[str, Any]],
    profile: str = "standard-agent",
    repository_owned_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Create a destination-specific manifest without copying source-owner evidence."""
    manifest = copy.deepcopy(source_manifest)
    manifest["repository"] = repository
    manifest["default_branch"] = default_branch
    manifest["profile"] = profile
    manifest["creation"] = {
        "method": "adopted-existing-repository",
        "adoption_profile": profile,
    }
    manifest["bootstrap"] = {}
    # Preserve the pinned, non-secret Gateway runtime contract from the
    # immutable Bootstrap source. Adoption does not provision App installs,
    # credentials, or trusted actors, but clearing this object would make the
    # generated consumer manifest contradict the required Gateway child bundle.
    manifest["gateway"] = copy.deepcopy(source_manifest.get("gateway", {}))
    manifest["identity"] = {"trusted_actor_ids": []}
    manifest["verification"] = {
        "last_verified_at": None,
        "state": "NOT_VERIFIED",
        "evidence": {},
    }
    manifest["template_provenance"] = {
        "used": True,
        "status": "ADOPTED_EXISTING_REPOSITORY",
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
    }
    manifest["template_distribution"] = {
        "source": "existing-repository-adoption",
        "repository_template_setting": "NOT_APPLICABLE",
        "copy_model": "reviewed adoption PR; destination Git history is preserved",
    }
    manifest["observed_state"] = {
        "status": "NOT_OBSERVED",
        "observed_at": None,
        "repository": {},
        "managed_paths": {},
    }
    manifest["applied_state"] = {
        "status": "APPLIED",
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
        "operations": [
            {
                "path": item["path"],
                "action": item["action"],
                "status": "applied",
                "expected_sha256": sha256(item["content"], item["path"]),
            }
            for item in sorted(applied_files, key=lambda value: value["path"])
        ],
    }
    manifest["migration_state"] = {"history": []}

    managed_paths: dict[str, dict[str, Any]] = {}
    for path, entry in sorted(selected_manifest["desired_state"]["managed_paths"].items()):
        managed_entry = _adopted_managed_path_entry(path, entry)
        if managed_entry is not None:
            managed_paths[path] = managed_entry
    for path in sorted(set(repository_owned_paths or [])):
        managed_paths[path] = {"owner": "repository-owned"}
    capability_entry = selected_manifest["desired_state"]["managed_paths"].get(".github/agent-capabilities.md", {})
    managed_paths[".github/agent-capabilities.md"] = {"owner": "externally-managed"}
    if isinstance(capability_entry.get("reconciliation"), dict):
        managed_paths[".github/agent-capabilities.md"]["reconciliation"] = capability_entry["reconciliation"]
    managed_paths["AGENTS.md"] = {"owner": "repository-owned"}
    manifest["desired_state"] = {
        "profile": profile,
        "components": copy.deepcopy(source_manifest["desired_state"]["components"]),
        "managed_paths": managed_paths,
    }

    validate_contract(manifest, schema, matrix, matrix_schema, repository)
    return manifest


def _open_adoption_issue(
    repository: str,
    source_commit: str,
    destination_sha: str,
    profile: str,
    paths: list[str],
    *,
    title: str,
    process_label_id: str | None,
) -> int:
    marker = f"bootstrap-adoption-source:{source_commit}:destination:{destination_sha}:profile:{profile}"
    existing = graphql_open_issues(repository, marker)
    if existing:
        return int(existing[0]["number"])
    snapshot = repository_snapshot(repository)
    body = (
        "## Goal\n"
        "Adopt the verified Bootstrap-managed baseline through one reviewable, issue-linked pull request.\n\n"
        "## Scope\n"
        f"- Source repository: mojtaba-arvin/github-repository-bootstrap at `{source_commit}`.\n"
        f"- Destination base SHA: `{destination_sha}`.\n"
        f"- Adoption profile: `{profile}`.\n"
        f"- Proposed paths: {len(paths)}.\n"
        f"- Paths: " + ", ".join(f"`{path}`" for path in paths) + "\n"
        "- Existing project-owned content is preserved; AGENTS.md integration is additive.\n"
        "- No default-branch write or repository-settings change is performed.\n\n"
        "## Acceptance\n"
        "- The Gateway Preview is READY with zero conflicts.\n"
        "- The Apply PR is based on the exact destination SHA and all managed paths pass read-back.\n"
        "- The default branch remains unchanged until this PR is merged.\n\n"
        f"Machine correlation marker: `{marker}`\n"
    )
    issue_input: dict[str, Any] = {"repositoryId": snapshot["id"], "title": title, "body": body}
    if process_label_id is not None:
        issue_input["labelIds"] = [process_label_id]
    result = graphql(
        "mutation($input:CreateIssueInput!){createIssue(input:$input){issue{number url}}}",
        {"input": issue_input},
    )
    issue = (result.get("createIssue") or {}).get("issue") or {}
    number = issue.get("number")
    if type(number) is not int:
        raise ValueError("GitHub GraphQL did not return the adoption tracking Issue number")
    return number


def _validate_actor_commit_identity(identity: dict[str, str] | None) -> dict[str, str]:
    """Fail closed unless Gateway supplied a non-bot identity from its trusted actor map."""
    if not isinstance(identity, dict):
        raise ValueError("COMMIT_IDENTITY_UNAVAILABLE: Gateway did not supply a trusted actor identity")
    name, email = identity.get("name"), identity.get("email")
    login = identity.get("login")
    if (
        not isinstance(name, str) or not name.strip()
        or not isinstance(email, str)
        or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
        or "bot" in name.lower()
        or "noreply" in email.lower()
        or "github-actions" in email.lower()
    ):
        raise ValueError("COMMIT_IDENTITY_INVALID: Gateway actor identity is missing, invalid, or bot-owned")
    result = {"name": name.strip(), "email": email.strip()}
    if login is not None:
        if (
            not isinstance(login, str)
            or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", login)
            or "[bot]" in login.lower()
            or login.lower() == "github-actions"
        ):
            raise ValueError("COMMIT_IDENTITY_LOGIN_INVALID: Gateway actor login is invalid or bot-owned")
        result["login"] = login
    return result


def _validate_destination_commit_identity(
    identity: dict[str, str],
    identity_policy: str,
) -> dict[str, str]:
    """Enforce the destination's exact maintainer author name/email contract."""
    if "<!-- maintainer-directed-ai-work -->" not in identity_policy:
        return identity

    inline_authors = re.findall(
        r"Git author \x60([^<\x60]+) <([^>\x60]+)>\x60",
        identity_policy,
        re.IGNORECASE,
    )
    names = re.findall(
        r"^\s*(?:[-*]\s*)?Name:\s*\x60([^\x60]+)\x60\s*$",
        identity_policy,
        re.IGNORECASE | re.MULTILINE,
    )
    emails = re.findall(
        r"^\s*(?:[-*]\s*)?Email:\s*\x60([^\x60]+)\x60\s*$",
        identity_policy,
        re.IGNORECASE | re.MULTILINE,
    )

    if len(inline_authors) == 1 and not names and not emails:
        expected_name, expected_email = inline_authors[0]
    elif not inline_authors and len(names) == 1 and len(emails) == 1:
        expected_name, expected_email = names[0], emails[0]
    else:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_CONTRACT_UNSUPPORTED")

    if identity.get("name") != expected_name.strip() or identity.get("email") != expected_email.strip():
        raise ValueError("DESTINATION_COMMIT_IDENTITY_MISMATCH")
    if not identity.get("login"):
        raise ValueError("DESTINATION_COMMIT_IDENTITY_ACTOR_LOGIN_REQUIRED")
    return identity


def _destination_expected_author_login(
    identity_policy: str,
    identity: dict[str, str],
) -> str | None:
    if "<!-- maintainer-directed-ai-work -->" not in identity_policy:
        return None

    declared_logins = re.findall(
        r"GitHub-resolved author is \x60([^\x60]+)\x60",
        identity_policy,
        re.IGNORECASE,
    )
    declared_logins.extend(
        re.findall(
            r"authenticated GitHub profile\s*\(\s*\x60([^\x60]+)\x60\s*,\s*matching name and email\s*\)",
            identity_policy,
            re.IGNORECASE,
        )
    )
    if len(set(login.strip() for login in declared_logins)) > 1:
        raise ValueError("DESTINATION_COMMIT_AUTHOR_LOGIN_CONTRACT_AMBIGUOUS")

    actor_login = identity.get("login")
    if not actor_login:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_ACTOR_LOGIN_REQUIRED")
    if declared_logins and declared_logins[0].strip() != actor_login:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_MISMATCH")
    return declared_logins[0].strip() if declared_logins else actor_login


def _destination_expected_committer_login(
    identity_policy: str,
    identity: dict[str, str],
) -> str | None:
    if "<!-- maintainer-directed-ai-work -->" not in identity_policy:
        return None

    committer_match = re.search(
        r"Git committer \x60([^<\x60]+) <([^>\x60]+)>\x60",
        identity_policy,
        re.IGNORECASE,
    )
    explicit_login = re.search(
        r"GitHub-resolved committer is \x60([^\x60]+)\x60",
        identity_policy,
        re.IGNORECASE,
    )
    if committer_match is None and explicit_login is None:
        return None
    if committer_match is not None and (
        committer_match.group(1).strip() != identity.get("name")
        or committer_match.group(2).strip() != identity.get("email")
    ):
        raise ValueError("DESTINATION_COMMITTER_IDENTITY_MISMATCH")

    actor_login = identity.get("login")
    if not actor_login:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_ACTOR_LOGIN_REQUIRED")
    if explicit_login is not None and explicit_login.group(1).strip() != actor_login:
        raise ValueError("DESTINATION_COMMITTER_IDENTITY_MISMATCH")
    return explicit_login.group(1).strip() if explicit_login is not None else actor_login


def _verify_destination_author_email_binding(
    repository: str,
    expected_identity: dict[str, str],
    expected_author_login: str,
    expected_committer_login: str | None = None,
) -> dict[str, str]:
    """Verify the exact author email already resolves to the trusted actor before any write."""
    if not expected_author_login:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_ACTOR_LOGIN_REQUIRED")
    owner, name = repository.split("/", 1)
    try:
        result = graphql(
            "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){defaultBranchRef{target{... on Commit{history(first:100){nodes{oid author{name email user{login}} committer{name email user{login}}}}}}}}}",
            {"owner": owner, "name": name},
        )
    except Exception as exc:
        raise ValueError("DESTINATION_COMMIT_IDENTITY_HISTORY_UNAVAILABLE") from exc

    repository_data = result.get("repository") or {}
    default_ref = repository_data.get("defaultBranchRef") or {}
    target = default_ref.get("target") or {}
    history = target.get("history") or {}
    nodes = history.get("nodes") or []
    author_match = next(
        (
            node for node in nodes
            if (node.get("author") or {}).get("name") == expected_identity["name"]
            and (node.get("author") or {}).get("email") == expected_identity["email"]
            and ((node.get("author") or {}).get("user") or {}).get("login") == expected_author_login
        ),
        None,
    )
    if author_match is None or not re.fullmatch(r"[0-9a-f]{40}", str(author_match.get("oid", ""))):
        raise ValueError("DESTINATION_COMMIT_IDENTITY_EMAIL_UNVERIFIED")

    evidence = {"author_commit_sha": author_match["oid"]}
    if expected_committer_login is not None:
        committer_match = next(
            (
                node for node in nodes
                if (node.get("committer") or {}).get("name") == expected_identity["name"]
                and (node.get("committer") or {}).get("email") == expected_identity["email"]
                and ((node.get("committer") or {}).get("user") or {}).get("login") == expected_committer_login
            ),
            None,
        )
        if committer_match is None or not re.fullmatch(r"[0-9a-f]{40}", str(committer_match.get("oid", ""))):
            raise ValueError("DESTINATION_COMMITTER_IDENTITY_EMAIL_UNVERIFIED")
        evidence["committer_commit_sha"] = committer_match["oid"]
    return evidence


def _verify_github_resolved_commit_identity(
    repository: str,
    commit_sha: str,
    expected_identity: dict[str, str],
    expected_author_login: str | None,
    expected_committer_login: str | None = None,
) -> None:
    """Verify GitHub resolves each identity field required by the destination policy."""
    owner, name = repository.split("/", 1)
    result = graphql(
        "query($owner:String!,$name:String!,$expression:String!){repository(owner:$owner,name:$name){object(expression:$expression){... on Commit{author{name email user{login}} committer{name email user{login}}}}}}",
        {"owner": owner, "name": name, "expression": commit_sha},
    )
    commit = ((result.get("repository") or {}).get("object") or {})
    author = commit.get("author") or {}
    if (
        author.get("name") != expected_identity["name"]
        or author.get("email") != expected_identity["email"]
    ):
        raise ValueError("GITHUB_COMMIT_AUTHOR_METADATA_IDENTITY_MISMATCH")
    if expected_author_login and (author.get("user") or {}).get("login") != expected_author_login:
        raise ValueError("GITHUB_COMMIT_AUTHOR_IDENTITY_NOT_RESOLVED_TO_TRUSTED_ACTOR")

    if expected_committer_login is not None:
        committer = commit.get("committer") or {}
        if (
            committer.get("name") != expected_identity["name"]
            or committer.get("email") != expected_identity["email"]
        ):
            raise ValueError("GITHUB_COMMIT_COMMITTER_METADATA_IDENTITY_MISMATCH")
        if (committer.get("user") or {}).get("login") != expected_committer_login:
            raise ValueError("GITHUB_COMMIT_COMMITTER_IDENTITY_NOT_RESOLVED_TO_TRUSTED_ACTOR")


def _destination_issue_title_policy_paths(agents_text: str) -> set[str]:
    """Return safe relative policy targets linked from AGENTS.md for bounded tree reads."""
    policy_links = re.findall(
        r"\[([^\]]*(?:commit|message)[^\]]*)\]\(([^)]+)\)",
        agents_text,
        re.IGNORECASE,
    )
    paths: set[str] = set()
    for _label, raw_target in policy_links:
        target = raw_target.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if (
            not target
            or target.startswith(("/", "\\"))
            or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target)
            or "?" in target
            or "#" in target
            or any(part in ("", ".", "..") for part in target.split("/"))
        ):
            continue
        paths.add((PurePosixPath("AGENTS.md").parent / PurePosixPath(target)).as_posix())
    return paths


def _destination_issue_title(
    agents_text: str,
    *,
    repository: str,
    target_tree: dict[str, dict[str, Any]],
    target_cache: dict[str, bytes],
    contributing_text: str = "",
) -> str:
    """Resolve and strictly validate the destination's canonical Issue-title policy."""
    direct_contract = re.search(
        r"<type>\s*\(\s*<scope>\s*\)\s*:\s*<[^>]*description[^>]*>",
        agents_text,
        re.IGNORECASE,
    )
    if direct_contract is None:
        issue_title_heading = re.search(
            r"^##\s+GitHub Issue title convention\s*$",
            contributing_text,
            re.IGNORECASE | re.MULTILINE,
        )
        if issue_title_heading is not None:
            section_start = issue_title_heading.end()
            next_heading = re.search(r"^##\s+", contributing_text[section_start:], re.MULTILINE)
            section_end = section_start + next_heading.start() if next_heading is not None else len(contributing_text)
            issue_title_policy_text = contributing_text[section_start:section_end]
            issue_title_format = re.search(
                r"`\s*<type>\s*\(\s*<scope>\s*\)\s*:\s*<short,\s*clear description>\s*`",
                issue_title_policy_text,
                re.IGNORECASE,
            )
            allowed_types_match = re.search(
                r"\btype must be one of\s+(.+?);",
                issue_title_policy_text,
                re.IGNORECASE | re.DOTALL,
            )
            allowed_types = (
                set(re.findall(r"`([a-z]+)`", allowed_types_match.group(1)))
                if allowed_types_match is not None
                else set()
            )
            scope_format = re.search(
                r"\bscope must be concise lowercase kebab-case\b",
                issue_title_policy_text,
                re.IGNORECASE,
            )
            if issue_title_format is None or "chore" not in allowed_types or scope_format is None:
                raise ValueError("DESTINATION_ISSUE_TITLE_CONTRACT_UNSUPPORTED")
        else:
            policy_links = re.findall(
                r"\[([^\]]*(?:commit|message)[^\]]*)\]\(([^)]+)\)",
                agents_text,
                re.IGNORECASE,
            )
            if len(policy_links) > 1:
                raise ValueError("DESTINATION_ISSUE_TITLE_POLICY_LINK_AMBIGUOUS")
            if policy_links:
                _label, raw_target = policy_links[0]
                target = raw_target.strip()
                if target.startswith("<") and target.endswith(">"):
                    target = target[1:-1].strip()
                if (
                    not target
                    or target.startswith(("/", "\\"))
                    or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target)
                    or "?" in target
                    or "#" in target
                    or any(part in ("", ".", "..") for part in target.split("/"))
                ):
                    raise ValueError("DESTINATION_ISSUE_TITLE_POLICY_LINK_UNSAFE")
                policy_path = (PurePosixPath("AGENTS.md").parent / PurePosixPath(target)).as_posix()
                entry = target_tree.get(policy_path)
                if (
                    entry is None
                    or entry.get("type") != "blob"
                    or entry.get("mode") not in ("100644", "100755")
                ):
                    raise ValueError("DESTINATION_ISSUE_TITLE_POLICY_UNREADABLE")
                try:
                    policy_text = decode_blob(repository, entry, target_cache).decode("utf-8")
                except (UnicodeDecodeError, KeyError, ValueError) as exc:
                    raise ValueError("DESTINATION_ISSUE_TITLE_POLICY_UNREADABLE") from exc
                conventional_format = re.search(
                    r"<type>\s*\(\s*<optional-scope>\s*\)\s*"
                    r"(?:<optional-breaking-marker>)?\s*:\s*<summary>",
                    policy_text,
                    re.IGNORECASE,
                )
                if (
                    re.search(r"\bConventional Commits\b", policy_text, re.IGNORECASE) is None
                    or conventional_format is None
                    or re.search(r"(?<![A-Za-z0-9-])chore(?![A-Za-z0-9-])", policy_text) is None
                ):
                    raise ValueError("DESTINATION_ISSUE_TITLE_POLICY_UNSUPPORTED")
            elif re.search(
                r"<type>\s*\(\s*<scope>\s*\)\s*:\s*<[^>]*description[^>]*>",
                contributing_text,
                re.IGNORECASE,
            ) is None:
                raise ValueError("DESTINATION_ISSUE_TITLE_CONTRACT_UNSUPPORTED")

    title = "chore(bootstrap): adopt shared repository baseline"
    if not re.fullmatch(r"[a-z]+\([a-z0-9-]+\): [a-z][a-z0-9 -]{0,180}", title) or len(title) > 200:
        raise ValueError("DESTINATION_ISSUE_TITLE_INVALID")
    return title

def _validate_destination_dco(contributing_text: str) -> None:
    """Never synthesize DCO sign-off; block only when destination makes it mandatory."""
    required = re.search(
        r"(?:\bDCO\b|Developer Certificate of Origin).{0,100}\b(?:required|mandatory|must)\b"
        r"|\b(?:required|mandatory|must)\b.{0,100}(?:\bDCO\b|Developer Certificate of Origin)",
        contributing_text,
        re.IGNORECASE | re.DOTALL,
    )
    if required:
        raise ValueError("DESTINATION_DCO_SIGNOFF_REQUIRED: contributor sign-off is required; Bootstrap will not generate it")



def preflight_destination_compatibility(
    *,
    repository: str,
    source_repository: str,
    source_commit: str,
    profile: str,
    target_base_sha: str,
    target_tree: dict[str, dict[str, Any]],
    agents_existing: bytes | None,
    target_cache: dict[str, bytes],
    commit_identity: dict[str, str] | None,
) -> dict[str, Any]:
    """Read and validate destination policy before any adoption mutation."""
    try:
        actor_identity = _validate_actor_commit_identity(commit_identity)
        agents_text = agents_existing.decode("utf-8") if agents_existing is not None else ""

        contributing_entry = target_tree.get("CONTRIBUTING.md")
        contributing_text = ""
        if contributing_entry is not None:
            if contributing_entry.get("type") != "blob" or contributing_entry.get("mode") not in ("100644", "100755"):
                raise ValueError("DESTINATION_CONTRIBUTING_UNREADABLE")
            contributing_text = decode_blob(repository, contributing_entry, target_cache).decode("utf-8")
        _validate_destination_dco(contributing_text)
        issue_title = _destination_issue_title(
            agents_text,
            repository=repository,
            target_tree=target_tree,
            target_cache=target_cache,
            contributing_text=contributing_text,
        )

        identity_entry = target_tree.get("COMMIT_IDENTITY.md")
        identity_policy = ""
        if identity_entry is not None:
            if identity_entry.get("type") != "blob" or identity_entry.get("mode") not in ("100644", "100755"):
                raise ValueError("DESTINATION_COMMIT_IDENTITY_UNREADABLE")
            identity_policy = decode_blob(repository, identity_entry, target_cache).decode("utf-8")
        ai_marker = "<!-- maintainer-directed-ai-work -->"
        actor_identity = _validate_destination_commit_identity(actor_identity, identity_policy)
        expected_author_login = _destination_expected_author_login(identity_policy, actor_identity)
        expected_committer_login = _destination_expected_committer_login(identity_policy, actor_identity)
        identity_evidence = None
        if ai_marker in identity_policy:
            identity_evidence = _verify_destination_author_email_binding(
                repository, actor_identity, expected_author_login, expected_committer_login
            )
        ai_disclosure = (
            "AI assistance: AI tools were used to inspect the repository, prepare the adoption plan, "
            "and generate the proposed baseline changes. The maintainer is responsible for reviewing "
            "and accepting this pull request."
        )
        pr_body_template = (
            "## Summary\nPropose adoption of the Bootstrap standard-agent capabilities.\n\n"
            f"- Source repository: {source_repository}\n"
            f"- Immutable source commit: `{source_commit}`\n"
            f"- Destination base SHA: `{target_base_sha}`\n"
            f"- Adoption profile: `{profile}`\n"
            "- Existing project-owned files and settings are preserved.\n"
            "- Template-initialization-only workflows and owner administration scripts are excluded.\n"
            "- The Task-v1 actor allowlist remains empty until the destination owner opts in through a separate reviewed change.\n"
            "- No repository settings, secrets, rulesets, branch protections, collaborators, or App installations are changed.\n"
            "- No default-branch write or automatic merge is performed.\n\n"
            "Review the changed files and run the destination's required checks before merging.\n\n"
            "Process issue: #<issue_number>\n"
            "Closes #<issue_number>"
        )
        if ai_marker in identity_policy:
            pr_body_template = ai_marker + "\n\n" + ai_disclosure + "\n\n" + pr_body_template
        if ai_marker in identity_policy and (ai_marker not in pr_body_template or ai_disclosure not in pr_body_template):
            raise ValueError("DESTINATION_AI_PR_DISCLOSURE_MISSING")

        labels_result = graphql(
            "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){labels(first:100){nodes{id name}}}}",
            {"owner": repository.split("/", 1)[0], "name": repository.split("/", 1)[1]},
        )
        label_nodes = ((labels_result.get("repository") or {}).get("labels") or {}).get("nodes") or []
        process_label_id = next(
            (item.get("id") for item in label_nodes if item.get("name") == "kind:process"),
            None,
        )
    except Exception as exc:
        return {
            "status": "BLOCKED",
            "reason": type(exc).__name__,
            "message": str(exc)[:500],
            "no_writes": True,
        }
    return {
        "status": "READY",
        "actor_identity": actor_identity,
        "expected_author_login": expected_author_login,
        "expected_committer_login": expected_committer_login,
        "identity_evidence": identity_evidence,
        "issue_title": issue_title,
        "process_label_id": process_label_id,
        "pr_body_template": pr_body_template,
        "destination_base_sha": target_base_sha,
    }



def load_gateway_contract_for_apply(source_root: Path, source_commit: str):
    """Load all three pinned Gateway contract results without dropping migration evidence."""
    gateway_source, capability_bases, routing_document_bases = load_gateway_source_contract(
        source_root, source_commit
    )
    return gateway_source, capability_bases, routing_document_bases

def create_adoption_pr(
    repository: str,
    source_repository: str,
    source_commit: str,
    source_root: Path,
    profile: str = "standard-agent",
    expected_plan_id: str | None = None,
    gateway_child_result: dict[str, Any] | None = None,
    commit_identity: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Apply only the exact previously previewed plan to one issue-linked branch."""
    from adoption import inspect_adoption

    if not expected_plan_id:
        return {"status": "BLOCKED_PREVIEW_ID_REQUIRED", "repository": repository, "message": "Apply requires the plan_id from a prior READY Preview; no writes were performed."}
    preview = inspect_adoption(repository, source_repository, source_commit, source_root, profile, gateway_child_result=gateway_child_result)
    if preview.get("status") != "READY":
        return preview
    if preview.get("plan_id") != expected_plan_id:
        return {
            "status": "STALE_PREVIEW",
            "repository": repository,
            "expected_plan_id": expected_plan_id,
            "actual_plan_id": preview.get("plan_id"),
            "destination_base_sha": preview.get("destination_base_sha"),
            "message": "The recomputed Preview differs from the supplied plan_id; no destination writes were performed.",
        }

    if preview.get("plan_mode") == "TEMPLATE_UPDATE":
        from template_update import create_update_pr
        return create_update_pr(
            repository,
            source_repository,
            source_commit,
            source_root,
            expected_plan_digest=expected_plan_id,
            expected_destination_base_sha=preview.get("destination_base_sha"),
            gateway_child_result=gateway_child_result,
            commit_identity=commit_identity,
        )

    source_manifest, selected_manifest, schema, matrix, matrix_schema, source_files, source_modes = source_bundle(
        source_repository, source_commit, source_root, profile
    )
    components = (source_manifest.get("desired_state") or {}).get("components", {})
    gateway_child_required = isinstance(components, dict) and isinstance(components.get("github-agent-gateway"), dict)
    gateway_source = None
    gateway_capability_bases: dict[str, bytes] = {}
    if gateway_child_required:
        gateway_source, gateway_capability_bases, _gateway_routing_document_bases = load_gateway_contract_for_apply(source_root, source_commit)
    elif gateway_child_result is not None:
        raise ValueError("GATEWAY_CHILD_NOT_CONFIGURED: child result supplied without a pinned Gateway component")
    if gateway_child_required and gateway_child_result is None:
        return {"status": "BLOCKED", "reason": "GATEWAY_CHILD_RESULT_REQUIRED", "gateway_child_validation": {"status": "MISSING", "required": True}, "no_writes": True}
    try:
        gateway_routing_block = gateway_routing_block_from_child_result(gateway_child_result) if gateway_child_required else None
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "BLOCKED", "reason": "GATEWAY_CHILD_RESULT_INVALID", "gateway_child_validation": {"status": "BLOCKED", "required": True}, "message": str(exc), "no_writes": True}
    target = repository_snapshot(repository)
    default_ref = target.get("defaultBranchRef")
    if not isinstance(default_ref, dict):
        raise ValueError("destination default branch is unavailable")
    target_default = default_ref.get("name")
    target_base_sha = ((default_ref.get("target") or {}).get("oid"))
    if target_default != preview.get("default_branch") or target_base_sha != preview.get("destination_base_sha"):
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "message": "Destination default branch moved after the adoption preview; rerun preview before applying.",
        }
    if not isinstance(target_base_sha, str) or not SHA_RE.fullmatch(target_base_sha):
        raise ValueError("destination base SHA is invalid")

    managed_paths = {
        path for path, item in selected_manifest["desired_state"]["managed_paths"].items()
        if item.get("owner") == "bootstrap-managed"
    }
    package_contract, package_paths = load_package_contract(source_root)
    gateway_paths = set(GATEWAY_CHILD_PATHS) if gateway_child_required else set()
    target_cache: dict[str, bytes] = {}
    base_target_paths = (
        managed_paths | package_paths | gateway_paths
        | {"bootstrap-manifest.json", "AGENTS.md", "CONTRIBUTING.md", "COMMIT_IDENTITY.md"}
    )
    _target_tree_sha, target_tree = tree_map(repository, target_base_sha, base_target_paths)
    # AGENTS.md can link to the canonical destination commit/message policy.
    # Read that exact safe relative path into the bounded tree before preflight.
    agents_policy_entry = target_tree.get("AGENTS.md")
    agents_policy_text = ""
    if (
        agents_policy_entry is not None
        and agents_policy_entry.get("type") == "blob"
        and agents_policy_entry.get("mode") in ("100644", "100755")
    ):
        try:
            agents_policy_text = decode_blob(repository, agents_policy_entry, target_cache).decode("utf-8")
        except (UnicodeDecodeError, KeyError, ValueError):
            agents_policy_text = ""
    linked_policy_paths = _destination_issue_title_policy_paths(agents_policy_text)
    if linked_policy_paths:
        _policy_tree_sha, linked_policy_entries = tree_map(
            repository, target_base_sha, linked_policy_paths
        )
        target_tree.update(linked_policy_entries)
    if target_tree.get("bootstrap-manifest.json") is not None:
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "message": "A destination manifest appeared after preview; no adoption write was performed.",
        }

    destination_files: dict[str, bytes] = {}
    destination_modes: dict[str, str] = {}
    for path in sorted(managed_paths):
        entry = target_tree.get(path)
        if entry is None:
            continue
        mode = entry.get("mode", "")
        destination_modes[path] = mode
        if entry.get("type") != "blob" or mode not in ("100644", "100755"):
            destination_files[path] = b""
            continue
        try:
            destination_files[path] = decode_blob(repository, entry, target_cache)
        except ValueError:
            destination_files[path] = b""
            destination_modes[path] = "UNREADABLE"

    gateway_destination_files: dict[str, bytes] = {}
    gateway_destination_modes: dict[str, str] = {}
    for child_path in sorted(gateway_paths | set(GATEWAY_CHILD_CONTEXT_PATHS)):
        child_entry = target_tree.get(child_path)
        if child_entry is None:
            continue
        child_mode = child_entry.get("mode", "")
        gateway_destination_modes[child_path] = child_mode
        if child_entry.get("type") != "blob" or child_mode not in ("100644", "100755"):
            gateway_destination_files[child_path] = b""
            continue
        try:
            gateway_destination_files[child_path] = decode_blob(repository, child_entry, target_cache)
        except ValueError:
            gateway_destination_files[child_path] = b""
            gateway_destination_modes[child_path] = "UNREADABLE"

    package_destination_files: dict[str, bytes] = {}
    invalid_package_destination_paths: set[str] = set()
    for path in sorted(package_paths):
        entry = target_tree.get(path)
        if entry is None:
            continue
        if entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755"):
            invalid_package_destination_paths.add(path)
            continue
        try:
            package_destination_files[path] = decode_blob(repository, entry, target_cache)
        except ValueError:
            invalid_package_destination_paths.add(path)

    plan = plan_adoption(
        repository=repository,
        source_commit=source_commit,
        destination_base_sha=target_base_sha,
        source_manifest=selected_manifest,
        source_files=source_files,
        source_modes=source_modes,
        destination_files=destination_files,
        destination_modes=destination_modes,
        reconciliation_bases={
            path: source_files[item["reconciliation"]["base_source_path"]]
            for path, item in selected_manifest["desired_state"]["managed_paths"].items()
            if isinstance(item, dict) and isinstance(item.get("reconciliation"), dict)
            and item["reconciliation"].get("base_source_path") in source_files
        },
        reconciliation_rules={
            path: {
                "version": item["reconciliation"].get("version"),
                "migration_id": item["reconciliation"].get("migration_id"),
                "base_sha256": item["reconciliation"].get("base_sha256"),
            }
            for path, item in selected_manifest["desired_state"]["managed_paths"].items()
            if isinstance(item, dict) and isinstance(item.get("reconciliation"), dict)
        },
    )
    package_report = validate_adoption_package(
        package_contract,
        source_root,
        package_destination_files,
        {item["path"] for item in plan.get("operations", [])},
        invalid_package_destination_paths,
    )
    attach_package_integrity(plan, package_report)
    plan["conflicts"].extend(path_ancestor_conflicts(managed_paths | gateway_paths, target_tree))
    if plan["conflicts"]:
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["summary"]["conflicts"] = len(plan["conflicts"])
        plan["summary"]["create"] = 0
        plan["summary"]["adopt_identical"] = 0
    if plan["status"] != "READY":
        return plan

    agents_entry = target_tree.get("AGENTS.md")
    agents_mode = "100644"
    agents_existing = None
    if agents_entry is not None:
        agents_mode = agents_entry.get("mode", "")
        if agents_entry.get("type") != "blob" or agents_mode not in ("100644", "100755"):
            return {"status": "BLOCKED", "repository": repository, "conflicts": [{"path": "AGENTS.md", "reason": "AGENTS_NOT_REGULAR_FILE"}]}
        try:
            agents_existing = decode_blob(repository, agents_entry, target_cache)
        except ValueError:
            return {"status": "BLOCKED", "repository": repository, "conflicts": [{"path": "AGENTS.md", "reason": "AGENTS_NOT_READABLE"}]}
    agents_plan = plan_agents_guidance(agents_existing, gateway_routing_block=gateway_routing_block, legacy_gateway_capabilities=gateway_destination_files.get(".github/agent-capabilities.md"))
    if agents_plan["status"] != "READY":
        return {"status": "BLOCKED", "repository": repository, "conflicts": [{"path": "AGENTS.md", "reason": agents_plan["reason"]}]}
    agents_plan["before_sha256"] = sha256(agents_existing, "AGENTS.md") if agents_existing is not None else None
    plan["agents_integration"] = {
        "status": "READY",
        "action": agents_plan["action"],
        "path": "AGENTS.md",
        "before_sha256": agents_plan.get("before_sha256"),
        "expected_sha256": sha256(agents_plan["content"], "AGENTS.md"),
        "before_mode": agents_mode if agents_existing is not None else None,
        "after_mode": agents_mode,
        "owner": "repository-owned",
        "migration_id": "bootstrap-agents-pointer-v1",
        "actual_chars": agents_plan.get("actual_chars", len(agents_plan["content"].decode("utf-8"))),
        "limit": agents_plan.get("limit", 6500),
        "reason": "preserve all existing instructions and keep only compact pointers to the skill catalog and Gateway capability document",
    }
    if gateway_child_required:
        capability_base, capability_base_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=gateway_destination_files,
            capability_bases=gateway_capability_bases,
        )
        gateway_plan = build_gateway_child_plan(
            child_result=gateway_child_result,
            target_repository=repository,
            default_branch=target_default,
            destination_base_sha=target_base_sha,
            gateway_source=gateway_source,
            destination_files=gateway_destination_files,
            destination_modes=gateway_destination_modes,
            capability_base=capability_base,
            capability_base_commit=capability_base_commit,
        )
        plan = combine_composite_plan(plan, gateway_plan, destination_base_sha=target_base_sha)
    else:
        plan["gateway_child_validation"] = {"status": "NOT_REQUIRED"}
    plan["package_integrity"] = package_report
    if plan.get("status") != "READY":
        return plan
    if gateway_child_required:
        plan["composite_plan_digest"] = plan_digest(canonical_plan_document(
            target_repository=repository,
            default_branch=target_default,
            destination_base_sha=target_base_sha,
            source_repository=source_repository,
            source_commit=source_commit,
            gateway_source=gateway_source,
            profile=profile,
            plan=plan,
        ))
    plan.update({
        "adoption_profile": profile,
        "excluded_template_initialization_paths": sorted(ADOPTION_EXCLUDED_PATHS),
        "default_branch": target_default,
        "next_action": "Review this read-only plan. Apply creates one destination pull request; no default-branch write is performed.",
        "inspected_managed_paths": len(managed_paths),
        "inventory_scope": "bounded Bootstrap-managed paths, the three Gateway child destinations, package dependency closure, AGENTS.md and manifest; unrelated application files are not enumerated",
    })
    plan = finalize_preview(plan)
    if plan.get("plan_id") != expected_plan_id:
        return {
            "status": "STALE_PREVIEW",
            "repository": repository,
            "expected_plan_id": expected_plan_id,
            "actual_plan_id": plan.get("plan_id"),
            "destination_base_sha": target_base_sha,
            "message": "The second read of source and destination did not reproduce the exact Preview plan; no destination writes were performed.",
        }

    applied_files: list[dict[str, Any]] = []
    for operation in plan["operations"]:
        source_path = operation["source_path"]
        if "content_base64" in operation:
            try:
                operation_content = base64.b64decode(operation["content_base64"], validate=True)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"invalid planned reconciliation payload for {operation['path']}") from exc
        else:
            operation_content = source_files[source_path]
        if sha256(operation_content, operation["path"]) != operation.get("sha256"):
            raise ValueError(f"planned content digest mismatch for {operation['path']}")
        applied_files.append({
            "path": operation["path"],
            "content": operation_content,
            "mode": operation["mode"],
            "action": _manifest_action_for_plan_action(operation.get("action", "create")),
        })
    if agents_plan["action"] != "noop":
        applied_files.append({
            "path": "AGENTS.md",
            "content": agents_plan["content"],
            "mode": agents_mode,
            "action": "create" if agents_plan["action"] == "create" else "replace",
        })

    manifest = build_adopted_manifest(
        source_manifest=source_manifest,
        selected_manifest=selected_manifest,
        schema=schema,
        matrix=matrix,
        matrix_schema=matrix_schema,
        repository=repository,
        default_branch=target_default,
        source_repository=source_repository,
        source_commit=source_commit,
        destination_base_sha=target_base_sha,
        applied_files=applied_files,
        profile=profile,
        repository_owned_paths=plan.get("repository_owned_paths", []),
    )
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    files_to_write = list(applied_files) + [{
        "path": "bootstrap-manifest.json",
        "content": manifest_bytes,
        "mode": "100644",
        "action": "create",
    }]
    expected_files = {item["path"]: item["content"] for item in files_to_write}
    changed_paths = sorted(expected_files)

    # Independent read-only Preflight; mutation authorization is withheld unless READY.
    preflight = preflight_destination_compatibility(
        repository=repository,
        source_repository=source_repository,
        source_commit=source_commit,
        profile=profile,
        target_base_sha=target_base_sha,
        target_tree=target_tree,
        agents_existing=agents_existing,
        target_cache=target_cache,
        commit_identity=commit_identity,
    )
    if preflight.get("status") != "READY":
        return {
            "status": "BLOCKED_DESTINATION_PREFLIGHT",
            "repository": repository,
            "reason": preflight.get("reason"),
            "message": preflight.get("message"),
            "destination_base_sha": target_base_sha,
            "writes_performed": False,
            "no_writes": True,
        }
    actor_identity = preflight["actor_identity"]
    expected_author_login = preflight["expected_author_login"]
    expected_committer_login = preflight["expected_committer_login"]
    identity_evidence = preflight["identity_evidence"]
    issue_title = preflight["issue_title"]
    process_label_id = preflight["process_label_id"]
    pr_body_template = preflight["pr_body_template"]

    try:
        latest_ref = graphql_ref(repository, f"refs/heads/{target_default}")
        latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
        is_current = destination_head_is_current(target_base_sha, latest_sha)
    except Exception as exc:
        return {
            "status": "BLOCKED_DESTINATION_PREFLIGHT",
            "repository": repository,
            "reason": type(exc).__name__,
            "message": str(exc)[:500],
            "destination_base_sha": target_base_sha,
            "writes_performed": False,
            "no_writes": True,
        }
    if not is_current:
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": target_base_sha,
            "actual_base_sha": latest_sha,
            "message": "Destination default branch moved during adoption planning; no branch or PR was created.",
        }

    issue_number = _open_adoption_issue(
        repository, source_commit, target_base_sha, profile, changed_paths,
        title=issue_title, process_label_id=process_label_id,
    )
    branch_name = adoption_branch_name(issue_number, source_commit, issue_title)
    existing_ref = graphql_ref(repository, f"refs/heads/{branch_name}")
    head_sha = None

    if existing_ref is not None:
        head_sha = (existing_ref.get("target") or {}).get("oid")
        if not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
            raise ValueError("existing adoption branch has no valid commit SHA")
        existing_commit = graphql_commit(repository, head_sha)
        parents = (existing_commit.get("parents") or {}).get("nodes", [])
        parent_sha = parents[0].get("oid") if parents else None
        if parent_sha != target_base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "message": "Existing adoption branch has a different destination parent; it was not changed.",
            }
        _tree_sha, existing_tree = tree_map(repository, head_sha, set(changed_paths))
        actual_files = {}
        for path in changed_paths:
            entry = existing_tree.get(path)
            if entry is not None:
                actual_files[path] = decode_blob(repository, entry, {})
        if not branch_content_matches_plan(parent_sha, target_base_sha, expected_files, actual_files):
            raise ValueError("existing adoption branch content differs from the deterministic adoption plan")
        for item in files_to_write:
            entry = existing_tree.get(item["path"])
            if entry is None or entry.get("type") != "blob" or entry.get("mode") != item["mode"]:
                raise ValueError(f"existing adoption branch mode differs from the plan for {item['path']}")
        try:
            _verify_github_resolved_commit_identity(repository, head_sha, actor_identity, expected_author_login, expected_committer_login)
        except Exception as exc:
            return {
                "status": "BLOCKED_EXISTING_BRANCH_IDENTITY",
                "repository": repository,
                "issue_number": issue_number,
                "branch_name": branch_name,
                "head_sha": head_sha,
                "reason": type(exc).__name__,
                "message": str(exc)[:500],
                "writes_performed": False,
                "no_writes": True,
            }
        pulls = graphql_open_pulls(repository, branch_name, target_default)
        for pull in pulls:
            if pull.get("headRefName") != branch_name:
                continue
            if (
                pull.get("headRefOid") != head_sha
                or pull.get("baseRefName") != target_default
                or f"Closes #{issue_number}" not in pull.get("body", "")
            ):
                raise ValueError("existing adoption PR does not match the verified branch and base")
            verified = graphql_pull(repository, int(pull["number"]))
            return {
                "status": "EXISTING_PR",
                "repository": repository,
                "issue_number": issue_number,
                "pull_request_number": verified["number"],
                "pull_request_url": verified.get("url"),
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "head_sha": head_sha,
                "verified_paths": changed_paths,
                "commit_identity_evidence": identity_evidence,
            }
    else:
        base_commit = graphql_commit(repository, target_base_sha)
        base_tree_sha = (base_commit.get("tree") or {}).get("oid")
        if not isinstance(base_tree_sha, str) or not SHA_RE.fullmatch(base_tree_sha):
            raise ValueError("destination commit has no valid tree SHA")
        tree_entries = []
        for item in files_to_write:
            blob = api("POST", f"repos/{repository}/git/blobs", {
                "content": base64.b64encode(item["content"]).decode("ascii"),
                "encoding": "base64",
            })
            blob_sha = blob.get("sha")
            if not isinstance(blob_sha, str) or not SHA_RE.fullmatch(blob_sha):
                raise ValueError("GitHub did not return a valid adoption blob SHA")
            tree_entries.append({
                "path": item["path"],
                "mode": item["mode"],
                "type": "blob",
                "sha": blob_sha,
            })
        new_tree = api("POST", f"repos/{repository}/git/trees", {
            "base_tree": base_tree_sha,
            "tree": tree_entries,
        })
        tree_sha = new_tree.get("sha")
        if not isinstance(tree_sha, str) or not SHA_RE.fullmatch(tree_sha):
            raise ValueError("GitHub did not return a valid adoption tree SHA")
        commit_payload: dict[str, Any] = {
            "message": f"chore(bootstrap): adopt baseline from {source_commit[:12]}",
            "tree": tree_sha,
            "parents": [target_base_sha],
        }
        commit_identity_metadata = {"name": actor_identity["name"], "email": actor_identity["email"]}
        commit_payload["author"] = commit_identity_metadata
        commit_payload["committer"] = commit_identity_metadata
        new_commit = api("POST", f"repos/{repository}/git/commits", commit_payload)
        head_sha = new_commit.get("sha")
        if not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
            raise ValueError("GitHub did not return a valid adoption commit SHA")
        try:
            _verify_github_resolved_commit_identity(repository, head_sha, actor_identity, expected_author_login)
        except Exception as exc:
            return {
                "status": "PARTIAL",
                "repository": repository,
                "issue_number": issue_number,
                "branch_name": branch_name,
                "commit_sha": head_sha,
                "reason": "COMMIT_IDENTITY_READBACK_FAILED",
                "message": str(exc)[:500],
                "commit_created": True,
                "branch_created": False,
                "pull_request_created": False,
                "writes_performed": True,
                "no_writes": False,
            }
        latest_ref = graphql_ref(repository, f"refs/heads/{target_default}")
        latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
        if latest_sha != target_base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "expected_base_sha": target_base_sha,
                "actual_base_sha": latest_sha,
                "message": "Destination default branch moved before adoption branch creation; no destination ref or PR was created.",
            }
        api("POST", f"repos/{repository}/git/refs", {
            "ref": f"refs/heads/{branch_name}",
            "sha": head_sha,
        })

    latest_ref = graphql_ref(repository, f"refs/heads/{target_default}")
    latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
    if latest_sha != target_base_sha:
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": target_base_sha,
            "actual_base_sha": latest_sha,
            "message": "Destination default branch moved before PR creation; adoption branch was left intact for inspection.",
        }

    pr_body = pr_body_template.replace("<issue_number>", str(issue_number))
    pr_result = graphql(
        "mutation($input:CreatePullRequestInput!){createPullRequest(input:$input){pullRequest{number url headRefOid baseRefName}}}",
        {"input": {
            "repositoryId": repository_snapshot(repository)["id"],
            "title": issue_title,
            "headRefName": branch_name,
            "baseRefName": target_default,
            "body": pr_body,
        }},
    )
    pull = (pr_result.get("createPullRequest") or {}).get("pullRequest") or {}
    number = pull.get("number")
    if type(number) is not int:
        raise ValueError("adoption branch was created but GitHub did not return a pull request number")

    verified_pr = graphql_pull(repository, number)
    if verified_pr.get("headRefOid") != head_sha or verified_pr.get("baseRefName") != target_default:
        raise ValueError("adoption pull request head or base changed before verification")
    _verified_tree_sha, verified_tree = tree_map(repository, head_sha, set(changed_paths))
    try:
        for path, expected in expected_files.items():
            entry = verified_tree.get(path)
            if entry is None:
                raise ValueError(f"adoption PR read-back is missing {path}")
            readback = decode_blob(repository, entry, {})
            expected_mode = next(item["mode"] for item in files_to_write if item["path"] == path)
            if entry.get("type") != "blob" or entry.get("mode") != expected_mode:
                raise ValueError(f"adoption PR read-back mode mismatch for {path}")
            if sha256(readback, path) != sha256(expected, path):
                raise ValueError(f"adoption PR read-back digest mismatch for {path}")
    except HashValidationError as exc:
        return {
            "status": "PARTIAL",
            "repository": repository,
            "issue_number": issue_number,
            "pull_request_number": number,
            "pull_request_url": verified_pr.get("url"),
            "head_sha": head_sha,
            "destination_base_sha": target_base_sha,
            "reason": "POST_WRITE_HASH_VALIDATION_ERROR",
            "message": f"PR was created but read-back hash validation could not complete: {exc}",
            "no_writes": False,
        }

    return {
        "status": "PULL_REQUEST_CREATED",
        "repository": repository,
        "issue_number": issue_number,
        "pull_request_number": number,
        "pull_request_url": verified_pr.get("url"),
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": target_base_sha,
        "head_sha": head_sha,
        "adoption_profile": profile,
        "verified_paths": changed_paths,
        "commit_identity_evidence": identity_evidence,
        "excluded_template_initialization_paths": sorted(ADOPTION_EXCLUDED_PATHS),
    }
