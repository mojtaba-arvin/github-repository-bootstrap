#!/usr/bin/env bash
set -euo pipefail

: "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
: "${GH_TOKEN:?GH_TOKEN is required}"
: "${GITHUB_RUN_ID:?GITHUB_RUN_ID is required}"
: "${GITHUB_SHA:?GITHUB_SHA is required}"
: "${DEFAULT_BRANCH:?DEFAULT_BRANCH is required}"
: "${ACTOR_ID:?ACTOR_ID is required}"
: "${GATEWAY_PERMISSION_ISSUE_NUMBER:?GATEWAY_PERMISSION_ISSUE_NUMBER is required}"
: "${GATEWAY_SOURCE_ISSUE_NUMBER:?GATEWAY_SOURCE_ISSUE_NUMBER is required}"
: "${GATEWAY_REQUEST_ID:?GATEWAY_REQUEST_ID is required}"
: "${GATEWAY_ACTOR_LOGIN:?GATEWAY_ACTOR_LOGIN is required}"

CORE="scripts/github-repository-bootstrap/initialize_template.py"
POLICY=".github/agent-policy.json"
MANIFEST="bootstrap-manifest.json"

current_default_sha="$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/$DEFAULT_BRANCH" --jq .object.sha)"
if [[ "$current_default_sha" != "$GITHUB_SHA" ]]; then
  echo "The destination default branch advanced after this workflow was dispatched. Rerun the workflow from the current default branch; no Issue, branch, or PR was changed." >&2
  exit 1
fi

# Compare the deterministic core output before creating any Issue or branch.
check_result="$(python - "$GITHUB_WORKSPACE" "$GITHUB_REPOSITORY" "$DEFAULT_BRANCH" "$ACTOR_ID" <<'PY'
import importlib.util
import sys
from pathlib import Path

root = Path(sys.argv[1])
repository, default_branch, actor_id = sys.argv[2], sys.argv[3], int(sys.argv[4])
module_path = root / "scripts/github-repository-bootstrap/initialize_template.py"
spec = importlib.util.spec_from_file_location("initialize_template", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
changes = module.transform(root, repository, default_branch, actor_id)
unchanged = all(Path(path).read_text(encoding="utf-8") == content for path, content in changes.items())
print("NO_CHANGES" if unchanged else "CHANGES_REQUIRED")
PY
)"
if [[ "$check_result" == "NO_CHANGES" ]]; then
  echo "Destination is already initialized; no Issue, branch, or PR was created."
  echo "already_initialized=true" >> "$GITHUB_OUTPUT"
  exit 0
fi
if [[ "$check_result" != "CHANGES_REQUIRED" ]]; then
  echo "Unexpected initializer preflight result; refusing to continue." >&2
  exit 1
fi

issue_number="$(gh issue list --state open --json number,body --limit 100 --jq '.[] | select((.body // "") | contains("<!-- bootstrap-template-initialization -->")) | .number' | head -n 1)"
if [[ -z "$issue_number" ]]; then
  issue_body="$(cat <<'EOF'
This Issue tracks the one-time initialization PR for a repository created from the Bootstrap template.

The Gateway-dispatched initialization workflow verifies the initiating human's effective admin role through a correlated Gateway permission attestation and prepares destination-specific identity and provenance. Review and merge the linked PR; no changes are pushed directly to the default branch.

<!-- bootstrap-template-initialization -->
EOF
)"
  if ! issue_url="$(gh issue create --title "chore: initialize template destination" --body "$issue_body" 2>&1)"; then
    echo "Unable to create the initialization Issue. Verify that Actions are enabled and the workflow token has issues:write. GitHub response: $issue_url" >&2
    exit 1
  fi
  issue_number="${issue_url##*/}"
fi

branch="chore/issue-${issue_number}-initialize-template"
existing_pr="$(gh pr list --state all --head "$branch" --json number,state,url,mergedAt --jq '.[0] // empty')"
existing_pr_number=""
existing_pr_url=""
if [[ -n "$existing_pr" ]]; then
  pr_state="$(jq -r '.state' <<< "$existing_pr")"
  existing_pr_number="$(jq -r '.number' <<< "$existing_pr")"
  existing_pr_url="$(jq -r '.url' <<< "$existing_pr")"
  merged_at="$(jq -r '.mergedAt // empty' <<< "$existing_pr")"
  if [[ -n "$merged_at" ]]; then
    echo "Initialization PR was already merged: $existing_pr_url"
    echo "already_initialized=true" >> "$GITHUB_OUTPUT"
    exit 0
  fi
  if [[ "$pr_state" == "CLOSED" ]]; then
    if ! gh pr reopen "$existing_pr_number"; then
      echo "Unable to reopen the existing initialization PR $existing_pr_url; inspect it before retrying." >&2
      exit 1
    fi
  fi
fi

if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
  git fetch origin "refs/heads/$branch:refs/remotes/origin/$branch"
  git switch --create "$branch" --track "origin/$branch"
  git fetch origin "refs/heads/$DEFAULT_BRANCH:refs/remotes/origin/$DEFAULT_BRANCH"
  if ! git merge --squash "origin/$DEFAULT_BRANCH"; then
    echo "The existing initialization branch conflicts with the current default branch. Resolve or delete that stale branch, then rerun this workflow." >&2
    exit 1
  fi
  if ! git diff --cached --quiet; then
    git config user.name "github-actions[bot]"
    git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
    git commit -m "chore: sync initialization branch with default"
  fi
else
  git switch --create "$branch"
fi

python "$CORE" \
  --repository "$GITHUB_REPOSITORY" \
  --default-branch "$DEFAULT_BRANCH" \
  --actor-id "$ACTOR_ID" \
  --root "$GITHUB_WORKSPACE" \
  --apply

git add "$POLICY" "$MANIFEST"
unexpected_paths=""
while IFS= read -r changed_path; do
  case "$changed_path" in
    "$POLICY"|"$MANIFEST"|"") ;;
    *) unexpected_paths+="$changed_path"$'\n' ;;
  esac
done < <(git diff --name-only "origin/$DEFAULT_BRANCH")
if [[ -n "$unexpected_paths" ]]; then
  echo "The initialization branch contains unexpected file changes; refusing to create a PR: $unexpected_paths" >&2
  exit 1
fi

if ! git diff --cached --quiet; then
  git config user.name "github-actions[bot]"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  git commit -m "chore: initialize destination template identity"
  if ! git push --set-upstream origin "$branch"; then
    echo "Unable to push the initialization branch. Verify that the workflow token has contents:write and that repository Actions policies permit branch pushes." >&2
    exit 1
  fi
fi

if [[ "$(git rev-list --count "origin/$DEFAULT_BRANCH..HEAD")" -eq 0 ]]; then
  echo "The initialization branch contains no changes relative to the default branch; no PR is necessary."
  echo "already_initialized=true" >> "$GITHUB_OUTPUT"
  exit 0
fi

pr_body="$(cat <<EOF
## Summary
- Set destination repository identity and template provenance.
- Enroll the Gateway-verified repository administrator as the initial Task-v1 trusted actor.
- Clear copied source-repository verification evidence.

Closes #$issue_number

<!-- bootstrap-initialization-run-id:$GITHUB_RUN_ID permission-issue:$GATEWAY_PERMISSION_ISSUE_NUMBER dispatch-issue:$GATEWAY_SOURCE_ISSUE_NUMBER request-id:$GATEWAY_REQUEST_ID actor-login:$GATEWAY_ACTOR_LOGIN actor-id:$ACTOR_ID -->
EOF
)"
if [[ -n "$existing_pr_number" ]]; then
  if ! gh pr edit "$existing_pr_number" --body "$pr_body"; then
    echo "Unable to refresh the existing initialization PR attestation. Verify pull-requests:write and inspect $existing_pr_url." >&2
    exit 1
  fi
  pr_url="$existing_pr_url"
else
  if ! pr_url="$(gh pr create --title "chore: initialize template destination" --body "$pr_body" --base "$DEFAULT_BRANCH" --head "$branch" 2>&1)"; then
    echo "Unable to create the initialization PR. In repository Settings > Actions > General, allow GitHub Actions to create pull requests; also verify pull-requests:write. The branch and Issue are retained for a safe retry. GitHub response: $pr_url" >&2
    exit 1
  fi
fi
echo "pr_url=$pr_url" >> "$GITHUB_OUTPUT"
echo "Created or refreshed initialization PR: $pr_url"
