#!/usr/bin/env bash
set -euo pipefail
usage() {
  cat <<'EOF'
Initialize a repository created from github-repository-bootstrap.
Usage: bash scripts/github-repository-bootstrap/initialize-template.sh [--apply]
Default mode is a read-only preview. --apply writes destination-specific identity
and clears copied verification evidence. The transformation core accepts explicit
inputs and can run in CI without a local gh authentication session.
EOF
}
apply_args=()
case "${1:-}" in
  --apply) apply_args=(--apply) ;;
  --help|-h|"") usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
gh auth status >/dev/null
repository="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
default_branch="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"
actor_id="$(gh api user --jq .id)"
python3 scripts/github-repository-bootstrap/initialize_template.py \
  --repository "$repository" --default-branch "$default_branch" \
  --actor-id "$actor_id" --root "$PWD" "${apply_args[@]}"
