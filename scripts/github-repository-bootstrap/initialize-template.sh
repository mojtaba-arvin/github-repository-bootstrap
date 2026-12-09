#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Initialize a repository created from github-repository-bootstrap.

Usage:
  bash scripts/github-repository-bootstrap/initialize-template.sh --apply

The script is read-only unless --apply is supplied. It discovers the destination
repository and authenticated GitHub user, configures that user as the initial
task-v1 trusted actor, updates the repository identity, and clears copied
source-repository verification evidence.
EOF
}

apply=false
case "${1:-}" in
  --apply) apply=true ;;
  --help|-h|"") usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

gh auth status >/dev/null
repository="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
default_branch="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"
actor_id="$(gh api user --jq .id)"

if [[ "$repository" == "mojtaba-arvin/github-repository-bootstrap" ]]; then
  echo "Refusing to initialize the source template repository itself." >&2
  exit 1
fi

if [[ -z "$repository" || -z "$default_branch" || ! "$actor_id" =~ ^[0-9]+$ ]]; then
  echo "Could not resolve destination repository, default branch, or numeric actor ID." >&2
  exit 1
fi

if [[ "$apply" != true ]]; then
  printf 'Would initialize repository: %s\nDefault branch: %s\nInitial trusted actor ID: %s\n' "$repository" "$default_branch" "$actor_id"
  echo "No files changed. Re-run with --apply to write the local configuration."
  exit 0
fi

python3 - "$repository" "$default_branch" "$actor_id" <<'PY'
from __future__ import annotations
import hashlib
import json
import sys
from pathlib import Path

repository, default_branch, actor_id = sys.argv[1:]
actor = int(actor_id)

policy_path = Path(".github/agent-policy.json")
policy = json.loads(policy_path.read_text(encoding="utf-8"))
policy["trusted_actor_ids"] = [actor]
policy_path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
policy_digest = hashlib.sha256(policy_path.read_bytes()).hexdigest()

manifest_path = Path("bootstrap-manifest.json")
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
manifest["repository"] = repository
manifest["default_branch"] = default_branch
manifest["creation"] = {"method": "github-template"}
manifest["identity"] = {"trusted_actor_ids": [actor]}
manifest["template_provenance"] = {
    "used": True,
    "source_repository": "mojtaba-arvin/github-repository-bootstrap",
}
manifest["template_distribution"] = {
    "source": "mojtaba-arvin/github-repository-bootstrap",
    "repository_template_setting": "NOT_APPLICABLE_TO_DESTINATION",
}
manifest["desired_state"]["managed_paths"][".github/agent-policy.json"]["sha256"] = policy_digest
manifest["observed_state"] = {
    "status": "NOT_OBSERVED",
    "observed_at": None,
    "repository": {},
    "managed_paths": {},
}
manifest["applied_state"] = {"status": "NOT_RECORDED", "operations": []}
manifest["verification"] = {
    "last_verified_at": None,
    "state": "NOT_VERIFIED",
    "evidence": {},
}
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

print(f"Initialized {repository} for actor ID {actor}.")
print("Copied source verification evidence was cleared; run the destination's own CI and settings audit.")
PY

echo "Review and commit .github/agent-policy.json and bootstrap-manifest.json before enabling task-v1."
