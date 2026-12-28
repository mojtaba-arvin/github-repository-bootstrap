#!/usr/bin/env bash
set -euo pipefail

# Audit by default. Repository mutations require the explicit --apply flag.
python3 - "$@" <<'PY'
from __future__ import annotations
import argparse
import base64
import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path



def load_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict):
        raise RuntimeError("bootstrap manifest must be a JSON object")
    return manifest


def desired_delete_branch_on_merge(manifest):
    administration = manifest.get("repository_administration")
    desired = administration.get("desired") if isinstance(administration, dict) else None
    if desired is None:
        return True
    if not isinstance(desired, dict):
        raise RuntimeError("repository_administration.desired must be an object")
    value = desired.get("delete_branch_on_merge", True)
    if type(value) is not bool:
        raise RuntimeError("repository_administration.desired.delete_branch_on_merge must be a boolean")
    return value

RULESET_NAME = "standard-main-governance"
TAG_RULESET_NAME = "protected-semver-tags"
BRANCH_RULESET_NAME = "canonical-branch-naming"
BRANCH_NAME_PATTERN = r"^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)/issue-[1-9][0-9]*(?:-recovery-[1-9][0-9]*)?)\n?$"
MANIFEST_PATH = "bootstrap-manifest.json"

def gateway_app_id():
    manifest = load_manifest()
    value = manifest.get("gateway", {}).get("app_id")
    if type(value) is not int or value <= 0:
        raise RuntimeError("bootstrap manifest must declare a positive gateway.app_id")
    return value

def branch_name_metadata_supported(repo):
    owner = repo.split("/", 1)[0]
    try:
        account = api("GET", f"users/{owner}")
    except RuntimeError:
        account = {}
    if account.get("type") == "User":
        return False
    try:
        organization = api("GET", f"orgs/{owner}")
    except RuntimeError:
        return False
    plan = organization.get("plan") if isinstance(organization, dict) else None
    return isinstance(plan, dict) and plan.get("name") in {"enterprise", "enterprise_cloud"}


def ensure_post_create_guard(repo, apply):
    """Install and verify the post-create branch-name guard where metadata rules are unavailable."""
    repo_state = api("GET", f"repos/{repo}")
    default_branch = repo_state.get("default_branch")
    if not isinstance(default_branch, str) or not default_branch:
        raise RuntimeError("repository default branch could not be determined")

    managed_files = {
        ".github/workflows/branch-name-enforcement.yml": Path(".github/workflows/branch-name-enforcement.yml"),
        "scripts/enforce_branch_name.py": Path("scripts/enforce_branch_name.py"),
    }
    missing = []
    for destination, source in managed_files.items():
        if not source.is_file():
            raise RuntimeError(f"Bootstrap source file is missing: {source}")
        desired = source.read_bytes()
        try:
            current = api("GET", f"repos/{repo}/contents/{destination}?ref={default_branch}")
        except RuntimeError as exc:
            message = str(exc)
            if "HTTP 404" not in message and "Not Found" not in message:
                raise
            current = None

        if current is None:
            missing.append((destination, desired))
            continue
        encoded = current.get("content")
        if not isinstance(encoded, str):
            raise RuntimeError(f"could not read existing branch guard file: {destination}")
        try:
            observed = base64.b64decode(encoded)
        except (ValueError, TypeError) as exc:
            raise RuntimeError(f"could not decode existing branch guard file: {destination}") from exc
        if observed != desired:
            raise RuntimeError(
                f"existing {destination} differs from the Bootstrap-managed source; "
                "refusing to overwrite an unverified local customization"
            )

    if missing and not apply:
        print(
            "Branch naming enforcement: NOT_CONFIGURED "
            "(audit only; would install create-event cleanup workflow and validator)"
        )
        return None

    for destination, content in missing:
        payload = {
            "message": f"chore(bootstrap): install branch naming guard ({destination})",
            "content": base64.b64encode(content).decode("ascii"),
            "branch": default_branch,
        }
        api("PUT", f"repos/{repo}/contents/{destination}", payload)

    # Read back both files after installation; never report success based only on write responses.
    for destination, source in managed_files.items():
        observed = api("GET", f"repos/{repo}/contents/{destination}?ref={default_branch}")
        if base64.b64decode(observed.get("content", "")) != source.read_bytes():
            raise RuntimeError(f"branch naming guard read-back failed: {destination}")

    print(
        "Branch naming enforcement: POST_CREATE_CLEANUP_APPLIED_VERIFIED "
        "(invalid refs are removed after creation; this is not pre-create blocking)"
    )
    return None


def ensure_branch_naming_ruleset(repo, apply):
    if not branch_name_metadata_supported(repo):
        return ensure_post_create_guard(repo, apply)
    rulesets = flatten(api("GET", f"repos/{repo}/rulesets?per_page=100", paginate=True))
    existing = [item for item in rulesets if item.get("name") == BRANCH_RULESET_NAME]
    required_rule = {
        "type": "branch_name_pattern",
        "parameters": {
            "name": "Canonical Bootstrap branch names",
            "negate": False,
            "operator": "regex",
            "pattern": BRANCH_NAME_PATTERN,
        },
    }
    expected_conditions = {"ref_name": {"include": ["~ALL"], "exclude": []}}
    if not existing:
        if not apply:
            print("Branch naming ruleset: NOT_CONFIGURED (would create canonical-branch-naming)")
            return None
        created = api("POST", f"repos/{repo}/rulesets", {
            "name": BRANCH_RULESET_NAME,
            "target": "branch",
            "enforcement": "active",
            "conditions": expected_conditions,
            "rules": [required_rule],
            "bypass_actors": [],
        })
        ruleset_id = created["id"]
    else:
        if len(existing) != 1:
            raise RuntimeError("multiple canonical-branch-naming rulesets exist; refusing ambiguous reconciliation")
        ruleset_id = existing[0]["id"]
        detail = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
        actual_rules = detail.get("rules", [])
        matching = [rule for rule in actual_rules if rule.get("type") == "branch_name_pattern"]
        if (detail.get("target") != "branch"
                or detail.get("enforcement") != "active"
                or detail.get("conditions") != expected_conditions
                or matching != [required_rule]
                or detail.get("bypass_actors", []) != []):
            raise RuntimeError("existing canonical-branch-naming ruleset conflicts; refusing to overwrite or weaken it")
    final = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
    final_rules = [rule for rule in final.get("rules", []) if rule.get("type") == "branch_name_pattern"]
    if (final.get("target") != "branch"
            or final.get("enforcement") != "active"
            or final.get("conditions") != expected_conditions
            or final_rules != [required_rule]
            or final.get("bypass_actors", []) != []):
        raise RuntimeError("canonical branch naming ruleset read-back failed")
    print("Branch naming ruleset: APPLIED_VERIFIED (all branches; exact canonical regex; no bypass actors)")
    return final

def ensure_tag_ruleset(repo, app_id, apply):
    rulesets = flatten(api("GET", f"repos/{repo}/rulesets?per_page=100", paginate=True))
    existing = [item for item in rulesets if item.get("name") == TAG_RULESET_NAME]
    required_rules = [{"type": "creation"}, {"type": "update"}, {"type": "deletion"}]
    required_bypass = {"actor_id": app_id, "actor_type": "Integration", "bypass_mode": "always"}
    role_bypass = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
    if not existing:
        if not apply:
            print("Version-tag ruleset: NOT_CONFIGURED (would create protected-semver-tags)")
            return None
        created = api("POST", f"repos/{repo}/rulesets", {
            "name": TAG_RULESET_NAME,
            "target": "tag",
            "enforcement": "active",
            "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
            "rules": required_rules,
            "bypass_actors": [role_bypass, required_bypass]
        })
        ruleset_id = created["id"]
    else:
        ruleset_id = existing[0]["id"]
        detail = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
        conditions = detail.get("conditions", {}).get("ref_name", {})
        if (detail.get("target") != "tag"
                or detail.get("enforcement") != "active"
                or conditions.get("include") != ["refs/tags/v*"]
                or conditions.get("exclude", [])):
            raise RuntimeError("existing protected-semver-tags ruleset conflicts; refusing to overwrite it")
        actual_rules = {item.get("type") for item in detail.get("rules", [])}
        if not {item["type"] for item in required_rules}.issubset(actual_rules):
            raise RuntimeError("existing protected-semver-tags ruleset is missing mandatory protections")
        actors = detail.get("bypass_actors", [])
        if required_bypass not in actors:
            if not apply:
                print("Version-tag ruleset: NEEDS_UPDATE (Gateway App bypass actor missing)")
                return detail
            updated_actors = list(actors)
            updated_actors.append(required_bypass)
            payload = {
                "name": detail["name"],
                "target": detail["target"],
                "enforcement": detail["enforcement"],
                "conditions": detail["conditions"],
                "rules": detail["rules"],
                "bypass_actors": updated_actors
            }
            api("PUT", f"repos/{repo}/rulesets/{ruleset_id}", payload)
    final = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
    final_conditions = final.get("conditions", {}).get("ref_name", {})
    final_types = {item.get("type") for item in final.get("rules", [])}
    if (final.get("target") != "tag" or final.get("enforcement") != "active"
            or final_conditions.get("include") != ["refs/tags/v*"]
            or final_conditions.get("exclude", [])
            or not {item["type"] for item in required_rules}.issubset(final_types)
            or required_bypass not in final.get("bypass_actors", [])):
        raise RuntimeError("version-tag ruleset read-back failed; Gateway App bypass or protections are not verified")
    print("Version-tag ruleset: APPLIED_VERIFIED (refs/tags/v*; Gateway App Integration bypass only)")
    return final

def gh(args, payload=None):
    command = ["gh", "api", *args]
    result = subprocess.run(command, input=None if payload is None else json.dumps(payload),
                            text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"gh api {' '.join(args[:3])} failed: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else None

def api(method, path, payload=None, paginate=False):
    args = (["--paginate", "--slurp"] if paginate else []) + ["--method", method, path]
    if payload is not None:
        args += ["--input", "-"]
    return gh(args, payload)

def flatten(value):
    if not isinstance(value, list):
        return value
    result = []
    for page in value:
        result.extend(page if isinstance(page, list) else [page])
    return result

def gateway_configuration(manifest):
    gateway = manifest.get("gateway")
    if not isinstance(gateway, dict):
        raise RuntimeError("bootstrap manifest has no Gateway configuration")
    repository = gateway.get("repository")
    visibility = gateway.get("visibility")
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise RuntimeError("bootstrap manifest gateway.repository must be owner/name")
    if visibility not in {"public", "private"}:
        raise RuntimeError("bootstrap manifest gateway.visibility must be public or private")
    return repository, visibility


def gateway_actions_permissions_request(
    gateway_repository, target_repository, gateway_visibility, method, *, is_private, body=None,
    timeout_seconds=600,
):
    """Use the configured Gateway GH-003 route for the single Actions workflow-permission endpoint."""
    if method not in {"GET", "PUT"}:
        raise RuntimeError("Actions workflow permission reconciliation supports only GET and PUT")
    if type(is_private) is not bool:
        raise RuntimeError("target repository visibility is unknown; refusing Gateway privacy routing")
    if is_private and gateway_visibility != "private":
        raise RuntimeError(
            "refusing to disclose a private target repository to a public Gateway Inbox; "
            "configure a private Gateway instance first"
        )
    if method == "GET" and body is not None:
        raise RuntimeError("GET Actions workflow permission request must not include a body")
    if method == "PUT" and body != {"can_approve_pull_request_reviews": True}:
        raise RuntimeError("PUT may only enable can_approve_pull_request_reviews; unrelated settings are immutable")

    request_id = "bootstrap-actions-pr-" + uuid.uuid4().hex
    params = {"method": method, "path": "/actions/permissions/workflow"}
    if body is not None:
        params["body"] = body
    envelope = {
        "schema_version": 1,
        "request_id": request_id,
        "operation": "rest.request",
        "target": {"repository": target_repository},
        "params": params,
    }
    issue = api("POST", f"repos/{gateway_repository}/issues", {
        "title": f"[Gateway Request] rest.request — {target_repository} Actions workflow permissions ({method})",
        "body": "gateway-request:v1\n" + json.dumps(envelope, sort_keys=True, separators=(",", ":")),
        "labels": ["gateway-request"],
    })
    issue_number = issue.get("number") if isinstance(issue, dict) else None
    if type(issue_number) is not int or issue_number <= 0:
        raise RuntimeError("Gateway did not return a valid request Issue number")
    issue_url = issue.get("html_url") or f"https://github.com/{gateway_repository}/issues/{issue_number}"
    deadline = time.monotonic() + timeout_seconds

    while True:
        comments = flatten(api(
            "GET",
            f"repos/{gateway_repository}/issues/{issue_number}/comments?per_page=100",
            paginate=True,
        ))
        matching_results = []
        for comment in comments if isinstance(comments, list) else []:
            comment_body = comment.get("body") if isinstance(comment, dict) else None
            if not isinstance(comment_body, str) or not comment_body.startswith("gateway-result:v1"):
                continue
            if f"Request: {request_id}" not in comment_body.splitlines():
                continue
            if "JSON result:" not in comment_body:
                raise RuntimeError(f"Gateway result for {request_id} has no JSON result payload")
            try:
                payload = json.loads(comment_body.split("JSON result:", 1)[1].strip())
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Gateway result for {request_id} contains invalid JSON") from exc
            matching_results.append(payload)

        if len(matching_results) > 1:
            raise RuntimeError(f"Gateway returned ambiguous terminal results for {request_id}")
        if matching_results:
            result = matching_results[0]
            if not isinstance(result, dict):
                raise RuntimeError("Gateway terminal result is not an object")
            if (
                result.get("request_id") != request_id
                or result.get("operation") != "rest.request"
                or result.get("repository") != target_repository
                or result.get("capability_id") != "GH-003"
            ):
                raise RuntimeError("Gateway terminal result does not match the exact request, target, and GH-003 capability")
            if result.get("status") != "ok":
                detail = result.get("message") or result.get("error") or result.get("data") or "Gateway rejected the request"
                detail = re.sub(r"\s+", " ", str(detail)).strip()[:400]
                raise RuntimeError(f"Gateway GH-003 {method} failed: {detail}")
            response = result.get("data")
            if not isinstance(response, dict) or response.get("method") != method or response.get("path") != "/actions/permissions/workflow":
                raise RuntimeError("Gateway response does not match the requested Actions workflow permission endpoint")
            return result

        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"Gateway request remains pending after {timeout_seconds}s; inspect {issue_url}; "
                "the repository must not be reported as fully configured"
            )
        time.sleep(5)


def gateway_actions_permissions_data(result):
    response = result.get("data") if isinstance(result, dict) else None
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError("Gateway Actions workflow permission read-back is missing its data object")
    return data


def ensure_actions_pr_creation_permission(repo, manifest, is_private):
    """Enable only the Actions PR-creation flag through Gateway, preserving default token permissions."""
    gateway_repository, gateway_visibility = gateway_configuration(manifest)
    try:
        before_result = gateway_actions_permissions_request(
            gateway_repository, repo, gateway_visibility, "GET", is_private=is_private
        )
        before = gateway_actions_permissions_data(before_result)
    except Exception as exc:
        raise RuntimeError(
            "Cannot inspect GitHub Actions pull-request creation permission. "
            "Requires Gateway Inbox issue-write access and target App repository Administration:read. "
            "Manual fallback: Settings > Actions > General > Workflow permissions > "
            "enable 'Allow GitHub Actions to create and approve pull requests'. "
            f"Gateway diagnostic: {exc}"
        ) from exc

    enabled = before.get("can_approve_pull_request_reviews")
    default_permissions = before.get("default_workflow_permissions")
    if type(enabled) is not bool:
        raise RuntimeError("Gateway read-back did not return boolean can_approve_pull_request_reviews")
    if default_permissions not in {"read", "write"}:
        raise RuntimeError("Gateway read-back did not return a supported default_workflow_permissions value")

    if enabled:
        after = before
        state = "ALREADY_ENABLED_VERIFIED"
    else:
        try:
            gateway_actions_permissions_request(
                gateway_repository,
                repo,
                gateway_visibility,
                "PUT",
                is_private=is_private,
                body={"can_approve_pull_request_reviews": True},
            )
        except Exception as exc:
            raise RuntimeError(
                "Cannot enable GitHub Actions pull-request creation. "
                "Requires target GitHub App repository Administration:write. "
                "Manual fallback: Settings > Actions > General > Workflow permissions > "
                "enable 'Allow GitHub Actions to create and approve pull requests'. "
                f"Gateway diagnostic: {exc}"
            ) from exc
        try:
            after_result = gateway_actions_permissions_request(
                gateway_repository, repo, gateway_visibility, "GET", is_private=is_private
            )
            after = gateway_actions_permissions_data(after_result)
        except Exception as exc:
            raise RuntimeError(
                "Actions pull-request creation was requested but its Gateway read-back failed; "
                "the repository is not fully configured. Requires target App repository "
                f"Administration:read. Diagnostic: {exc}"
            ) from exc
        state = "APPLIED_VERIFIED"

    if after.get("can_approve_pull_request_reviews") is not True:
        raise RuntimeError(
            "Actions pull-request creation permission read-back mismatch. "
            "Manual fallback: Settings > Actions > General > Workflow permissions > "
            "enable 'Allow GitHub Actions to create and approve pull requests'."
        )
    if after.get("default_workflow_permissions") != default_permissions:
        raise RuntimeError("Actions reconciliation changed default_workflow_permissions; refusing unrelated permission changes")
    print("Actions pull-request creation permission:", state)
    return after


def main():
    parser = argparse.ArgumentParser(description="Audit or apply standard repository bootstrap settings.")
    parser.add_argument("repository", help="owner/name")
    parser.add_argument("--apply", action="store_true", help="apply settings; default is read-only audit")
    parser.add_argument("--required-check-context")
    parser.add_argument("--verified-check-sha")
    args = parser.parse_args()
    if args.repository.count("/") != 1:
        parser.error("repository must be owner/name")
    repo = args.repository
    manifest = load_manifest()
    delete_branch_on_merge = desired_delete_branch_on_merge(manifest)

    subprocess.run(["gh", "auth", "status"], check=True, stdout=subprocess.DEVNULL)
    actor = gh(["user"])
    state = api("GET", f"repos/{repo}")
    if state.get("full_name", "").lower() != repo.lower():
        raise RuntimeError("repository identity read-back mismatch")
    if not state.get("permissions", {}).get("admin"):
        raise RuntimeError("authenticated identity lacks repository admin permission")
    if state.get("default_branch") != "main":
        raise RuntimeError(f"expected default branch main, observed {state.get('default_branch')!r}")

    branch = api("GET", f"repos/{repo}/branches/main")
    rulesets = flatten(api("GET", f"repos/{repo}/rulesets?per_page=100", paginate=True))
    print("Authenticated operator:", actor.get("login"), "(user ID:", actor.get("id"), ")")
    print("Repository:", state["full_name"])
    print("Default branch HEAD:", branch["commit"]["sha"])
    print("Main protected flag:", branch.get("protected"))
    print("Merge settings:", {k: state.get(k) for k in ("allow_squash_merge","allow_merge_commit","allow_rebase_merge","delete_branch_on_merge","allow_auto_merge")})
    print("Delete branch on merge desired:", delete_branch_on_merge)
    print("Discussions:", state.get("has_discussions"))
    print("Rulesets:", json.dumps(rulesets, sort_keys=True))
    for endpoint in ("actions/permissions", "actions/permissions/workflow", "branches/main/protection"):
        try:
            print(endpoint + ":", json.dumps(api("GET", f"repos/{repo}/{endpoint}"), sort_keys=True))
        except RuntimeError as exc:
            print(endpoint + ": UNVERIFIED (" + str(exc) + ")")

    if not args.apply:
        app_id = gateway_app_id()
        ensure_tag_ruleset(repo, app_id, False)
        ensure_branch_naming_ruleset(repo, False)
        print("PREPARED_NOT_APPLIED: read-only audit completed.")
        return 0

    context, sha = args.required_check_context, args.verified_check_sha
    if not context or not sha or len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise RuntimeError("--apply requires an exact check context and full lowercase PR-head SHA")

    prs = flatten(api("GET", f"repos/{repo}/pulls?state=all&per_page=100", paginate=True))
    matches = [p for p in prs if p.get("head", {}).get("sha") == sha
               and p.get("base", {}).get("ref") == "main"
               and (p.get("state") == "open" or p.get("merged_at"))]
    if not matches:
        raise RuntimeError("verified SHA is not the head of an open or merged PR targeting main")
    check_pages = api("GET", f"repos/{repo}/commits/{sha}/check-runs?per_page=100", paginate=True)
    checks = []
    for page in (check_pages if isinstance(check_pages, list) else [check_pages]):
        if not isinstance(page, dict) or not isinstance(page.get("check_runs"), list):
            raise RuntimeError("check-run pagination returned malformed data; failing closed")
        checks.extend(page["check_runs"])
    matching_checks = [c for c in checks if c.get("name") == context and c.get("head_sha") == sha]
    if not matching_checks:
        raise RuntimeError(f"no {context!r} check exists on exact PR head {sha}")
    latest_check = max(matching_checks, key=lambda c: int(c.get("id", 0)))
    if latest_check.get("status") != "completed" or latest_check.get("conclusion") != "success":
        raise RuntimeError(
            f"latest {context!r} check on exact PR head is "
            f"{latest_check.get('status')}/{latest_check.get('conclusion')}; refusing stale success"
        )

    target_private = state.get("private")
    actions_permissions = ensure_actions_pr_creation_permission(repo, manifest, target_private)
    actions_default_workflow_permissions = actions_permissions["default_workflow_permissions"]
    gateway_repository, gateway_visibility = gateway_configuration(manifest)

    app_id = gateway_app_id()
    ensure_tag_ruleset(repo, app_id, True)
    ensure_branch_naming_ruleset(repo, True)

    # Preserve Description, Homepage, Topics, Actions enablement, secrets, variables,
    # App installations, collaborators, and all unspecified repository features.
    api("PATCH", f"repos/{repo}", {
        "allow_squash_merge": True,
        "allow_merge_commit": False,
        "allow_rebase_merge": False,
        "delete_branch_on_merge": delete_branch_on_merge,
        "allow_auto_merge": True,
        "has_discussions": True
    })

    rulesets = api("GET", f"repos/{repo}/rulesets?per_page=100")
    existing = [r for r in rulesets if r.get("name") == RULESET_NAME]
    if not existing:
        created = api("POST", f"repos/{repo}/rulesets", {
            "name": RULESET_NAME,
            "target": "branch",
            "enforcement": "active",
            "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
            "rules": [
                {"type": "deletion"},
                {"type": "non_fast_forward"},
                {"type": "required_linear_history"},
                {"type": "pull_request", "parameters": {
                    "required_approving_review_count": 0,
                    "dismiss_stale_reviews_on_push": False,
                    "require_code_owner_review": False,
                    "require_last_push_approval": False,
                    "required_review_thread_resolution": True
                }},
                {"type": "required_status_checks", "parameters": {
                    "strict_required_status_checks_policy": True,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": context}]
                }}
            ],
            "bypass_actors": []
        })
        ruleset_id = created["id"]
    else:
        ruleset_id = existing[0]["id"]
        detail = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
        if detail.get("enforcement") != "active" or detail.get("target") != "branch":
            raise RuntimeError("existing standard-main-governance ruleset conflicts; refusing to overwrite it")

    # Read back every setting changed above.
    final_repo = api("GET", f"repos/{repo}")
    final_actions_result = gateway_actions_permissions_request(
        gateway_repository, repo, gateway_visibility, "GET", is_private=target_private
    )
    final_actions = gateway_actions_permissions_data(final_actions_result)
    final_ruleset = api("GET", f"repos/{repo}/rulesets/{ruleset_id}")
    types = {rule.get("type") for rule in final_ruleset.get("rules", [])}
    required_contexts = []
    pull_request_parameters = {}
    strict_status_checks = False
    for rule in final_ruleset.get("rules", []):
        if rule.get("type") == "required_status_checks":
            status_parameters = rule.get("parameters", {})
            required_contexts = [x.get("context") for x in status_parameters.get("required_status_checks", [])]
            strict_status_checks = status_parameters.get("strict_required_status_checks_policy") is True
        if rule.get("type") == "pull_request":
            pull_request_parameters = rule.get("parameters", {})
    ref_conditions = final_ruleset.get("conditions", {}).get("ref_name", {})
    include = ref_conditions.get("include", [])
    exclude = ref_conditions.get("exclude", [])
    if final_ruleset.get("enforcement") != "active" or include != ["refs/heads/main"] or exclude:
        raise RuntimeError("ruleset read-back is not active exclusively on main")
    if final_ruleset.get("bypass_actors", []):
        raise RuntimeError("ruleset read-back contains unexpected bypass actors")
    if not {"deletion","non_fast_forward","required_linear_history","pull_request","required_status_checks"}.issubset(types):
        raise RuntimeError("ruleset read-back is missing mandatory rules")
    if context not in required_contexts:
        raise RuntimeError("exact aggregate check is not required by the ruleset")
    if not strict_status_checks:
        raise RuntimeError("ruleset does not require strict up-to-date status checks")
    if pull_request_parameters.get("required_approving_review_count") != 0:
        raise RuntimeError("ruleset unexpectedly requires human approvals")
    if pull_request_parameters.get("required_review_thread_resolution") is not True:
        raise RuntimeError("ruleset does not require review-thread resolution")
    if not (final_repo.get("allow_squash_merge") is True
            and final_repo.get("allow_merge_commit") is False
            and final_repo.get("allow_rebase_merge") is False
            and final_repo.get("delete_branch_on_merge") is delete_branch_on_merge
            and final_repo.get("allow_auto_merge") is True
            and final_repo.get("has_discussions") is True):
        raise RuntimeError("repository settings read-back does not match desired baseline")
    if not (
        final_actions.get("default_workflow_permissions") == actions_default_workflow_permissions
        and final_actions.get("can_approve_pull_request_reviews") is True
    ):
        raise RuntimeError("Actions workflow permission read-back does not match the Gateway-reconciled desired state")

    print("APPLIED_VERIFIED: repository settings and active main ruleset were read back.")
    print("Required aggregate check:", context, "on exact PR head:", sha)
    try:
        actions_state = api("GET", f"repos/{repo}/actions/permissions")
        print("Actions enabled:", actions_state.get("enabled"))
    except RuntimeError as exc:
        print("Actions availability: UNVERIFIED (" + str(exc) + ")")
    print("No attempt was made to change Actions availability.")
    print("Gateway task execution remains UNVERIFIED until a harmless inspect task run succeeds.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("BLOCKED_OR_PARTIAL:", exc, file=sys.stderr)
        raise SystemExit(2)
PY
# github-repository-bootstrap-version: 1
