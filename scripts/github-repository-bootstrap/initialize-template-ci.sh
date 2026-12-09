#!/usr/bin/env bash
set -euo pipefail

: "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
: "${GH_TOKEN:?GH_TOKEN is required}"
: "${GITHUB_RUN_ID:?GITHUB_RUN_ID is required}"
: "${DEFAULT_BRANCH:?DEFAULT_BRANCH is required}"
: "${ACTOR_ID:?ACTOR_ID is required}"

CORE="scripts/github-repository-bootstrap/initialize_template.py"
POLICY=".github/agent-policy.json"
MANIFEST="bootstrap-manifest.json"

# Compare the deterministic core output with the checked-out destination before
# creating any Issue or branch. Exit immediately when the destination is ready.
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
  exit 0
fi
if [[ "$check_result" != "CHANGES_REQUIRED" ]]; then
  echo "Unexpected initializer preflight result; refusing to continue." >&2
  exit 1
fi

existing_initialization_pr="$(gh pr list --state open --json url,body --limit 100 --jq '.[] | select((.body // "") | contains("<!-- bootstrap-initialization-run-id:")) | .url' | head -n 1)"
if [[ -n "$existing_initialization_pr" ]]; then
  echo "An initialization PR is already open: $existing_initialization_pr"
  echo "pr_url=$existing_initialization_pr" >> "$GITHUB_OUTPUT"
  exit 0
fi

issue_number="$(gh issue list --state open --json number,body --limit 100 \
  --jq '.[] | select((.body // "") | contains("<!-- bootstrap-template-initialization -->")) | .number' | head -n 1)"
if [[ -z "$issue_number" ]]; then
  issue_body="$(cat <<'EOF'
This Issue tracks the one-time initialization PR for a repository created from the Bootstrap template.

The initialization workflow validates the initiating human and prepares destination-specific identity and provenance. Review and merge the linked PR; no changes are pushed directly to the default branch.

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
if [[ -n "$existing_pr" ]]; then
  pr_state="$(jq -r '.state' <<< "$existing_pr")"
  pr_number="$(jq -r '.number' <<< "$existing_pr")"
  pr_url="$(jq -r '.url' <<< "$existing_pr")"
  merged_at="$(jq -r '.mergedAt // empty' <<< "$existing_pr")"
  if [[ -n "$merged_at" ]]; then
    echo "Initialization PR was already merged: $pr_url"
    exit 0
  fi
  if [[ "$pr_state" == "OPEN" ]]; then
    echo "An initialization PR is already open: $pr_url"
    echo "pr_url=$pr_url" >> "$GITHUB_OUTPUT"
    exit 0
  fi
  if ! gh pr reopen "$pr_number"; then
    echo "Unable to reopen the existing initialization PR $pr_url; inspect it before retrying." >&2
    exit 1
  fi
  echo "Reopened existing initialization PR: $pr_url"
  echo "pr_url=$pr_url" >> "$GITHUB_OUTPUT"
  exit 0
fi

if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
  git fetch origin "refs/heads/$branch:refs/remotes/origin/$branch"
  git switch --create "$branch" --track "origin/$branch"
  git fetch origin "refs/heads/$DEFAULT_BRANCH:refs/remotes/origin/$DEFAULT_BRANCH"
  if ! git merge --no-edit "origin/$DEFAULT_BRANCH"; then
    echo "The existing initialization branch conflicts with the current default branch. Resolve or delete that stale branch, then rerun this workflow." >&2
    exit 1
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
unexpected_paths="$(git diff --name-only "origin/$DEFAULT_BRANCH" | grep -Ev '^\.github/agent-policy\.json$|^bootstrap-manifest\.json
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
  exit 0
fi

pr_body="$(cat <<EOF
## Summary
- Set destination repository identity and template provenance.
- Enroll the verified repository owner as the initial Task-v1 trusted actor.
- Clear copied source-repository verification evidence.

Closes #$issue_number

<!-- bootstrap-initialization-run-id:$GITHUB_RUN_ID actor-id:$ACTOR_ID -->
EOF
)"
if ! pr_url="$(gh pr create --title "chore: initialize template destination" --body "$pr_body" --base "$DEFAULT_BRANCH" --head "$branch" 2>&1)"; then
  echo "Unable to create the initialization PR. In repository Settings → Actions → General, allow GitHub Actions to create pull requests; also verify pull-requests:write. The branch and Issue are retained for a safe retry. GitHub response: $pr_url" >&2
  exit 1
fi
echo "pr_url=$pr_url" >> "$GITHUB_OUTPUT"
echo "Created initialization PR: $pr_url"
 || true)"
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
  exit 0
fi

pr_body="$(cat <<EOF
## Summary
- Set destination repository identity and template provenance.
- Enroll the verified repository owner as the initial Task-v1 trusted actor.
- Clear copied source-repository verification evidence.

Closes #$issue_number

<!-- bootstrap-initialization-run-id:$GITHUB_RUN_ID actor-id:$ACTOR_ID -->
EOF
)"
if ! pr_url="$(gh pr create --title "chore: initialize template destination" --body "$pr_body" --base "$DEFAULT_BRANCH" --head "$branch" 2>&1)"; then
  echo "Unable to create the initialization PR. In repository Settings → Actions → General, allow GitHub Actions to create pull requests; also verify pull-requests:write. The branch and Issue are retained for a safe retry. GitHub response: $pr_url" >&2
  exit 1
fi
echo "pr_url=$pr_url" >> "$GITHUB_OUTPUT"
echo "Created initialization PR: $pr_url"
