#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Initialize a repository created from github-repository-bootstrap.
Usage: bash scripts/github-repository-bootstrap/initialize-template.sh [--apply]
Default mode is a read-only preview. --apply writes destination-specific identity
and clears copied verification evidence. Initialization requires a human account
with verified admin permission on a non-fork destination repository.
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
permission="$(gh api "repos/$repository/collaborators/$actor_login/permission" --jq .permission)"

if [[ "$is_fork" != "false" || "$actor_type" != "User" || "$permission" != "admin" ]]; then
  echo "Initialization requires a human account with verified admin permission on a non-fork destination." >&2
  exit 1
fi

python3 scripts/github-repository-bootstrap/initialize_template.py \
  --repository "$repository" \
  --default-branch "$default_branch" \
  --actor-id "$actor_id" \
  --root "$PWD" "${apply_args[@]}"
