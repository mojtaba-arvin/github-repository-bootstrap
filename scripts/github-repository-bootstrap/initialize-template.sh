#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Initialize a repository created from github-repository-bootstrap.
Usage: bash scripts/github-repository-bootstrap/initialize-template.sh [--apply]
Default mode is a read-only preview. --apply writes destination-specific identity
and clears copied verification evidence. Initialization requires a human account with ADMIN viewer permission on a non-fork destination.
Only the Personal repository owner is enrolled as a Task-v1 trusted actor; Organization
admins and non-owner Personal admins leave the actor allowlist unchanged.
EOF
}

apply_args=()
case "${1:-}" in
  --apply) apply_args=(--apply) ;;
  --help|-h|"") usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
if [[ "$#" -gt 1 ]]; then
  usage >&2
  exit 2
fi

gh auth status >/dev/null
repository="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
default_branch="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"
is_fork="$(gh repo view --json isFork --jq .isFork)"
actor_login="$(gh api user --jq .login)"
actor_id="$(gh api user --jq .id)"
actor_type="$(gh api "users/$actor_login" --jq .type)"
owner_type="$(gh api "repos/$repository" --jq .owner.type)"
owner_id="$(gh api "repos/$repository" --jq .owner.id)"
permission="$(gh repo view --json viewerPermission --jq .viewerPermission)"

if [[ "$is_fork" != "false" || "$actor_type" != "User" || "$permission" != "ADMIN" || ( "$owner_type" != "User" && "$owner_type" != "Organization" ) ]]; then
  echo "Initialization requires a human account with ADMIN viewer permission on a non-fork destination." >&2
  exit 1
fi

actor_args=()
if [[ "$owner_type" == "User" && "$owner_id" == "$actor_id" ]]; then
  actor_args=(--actor-id "$actor_id")
else
  echo "Trusted actor enrollment skipped: only the Personal repository owner can be enrolled through this initializer. The existing allowlist is preserved; Task-v1 remains disabled if it is empty."
fi

python3 scripts/github-repository-bootstrap/initialize_template.py \
  --repository "$repository" \
  --default-branch "$default_branch" \
  "${actor_args[@]}" \
  --root "$PWD" "${apply_args[@]}"
