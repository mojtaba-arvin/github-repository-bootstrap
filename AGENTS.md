# Agent guidance

## Repository contribution contract

- Read `docs/branch-naming-policy.md`, `docs/commit-message-policy.md`, and `docs/repository-governance.md` before creating branches, commits, or pull requests.
- Every human-authored task branch must be linked to a real open Issue in this repository and match the canonical pattern in `docs/branch-naming-policy.md`. Validate it with `python3 scripts/check_branch_name.py <branch>` before creating/pushing it.
- Validate each commit message with `python3 scripts/check_commit_message.py --file <message-file>`. Install the local hook with `python3 scripts/install_git_hooks.py`.
- Open a pull request against `main`, include `Closes #NUMBER` in its body, and use a compliant Conventional Commit title. The PR workflow validates the branch name, Issue linkage, title, every commit subject, and policy tests.
- Do not rewrite shared or merged history, force-push, bypass rulesets, weaken checks, or fabricate review/CI evidence.
- Keep documentation and code in English.

## GitHub operations and repository-local execution

Use the connected GitHub integration directly for supported GitHub API operations when it already provides the required capability. For repository inspection, shell, build, and test execution, use this repository's target-local task-v1 workflow when Actions are enabled. First read `.github/agent-capabilities.md` and verify `.github/agent-policy.json` and `.github/workflows/agent-task.yml`; submit only the strict task-v1 envelope to a non-PR Issue or Issue comment, using an enabled fixed task type and an immutable target commit SHA that contains its task script. Wait for and verify the exact target Actions run, request ID, target SHA, and result before reporting completion. This workflow runs inside the target repository's own Actions context with `contents: read` and no secrets. It checks out pinned public Gateway parser code only; it is not the central Gateway Issue Inbox and does not send target identifiers or task payloads to that public service. It requires no Organization, Gateway App installation, PAT, or cross-repository execution path. The reusable template ships with an empty trusted actor allowlist; each new repository owner must run scripts/github-repository-bootstrap/initialize-template.sh --apply, review and commit the resulting policy/manifest changes, before using task-v1.

The central Gateway Issue Inbox / App-backed control plane is a separate optional integration. Use the operator's own Gateway instance and App. The public upstream Gateway accepts only verified public targets; private targets require a private operator-owned Gateway fork and its own App. Never submit private repository identifiers or operational data to the public upstream. Organization Projects (GH-018) is optional and central-only; it requires Organization Projects permission and a target repository owned by the same Organization as the Project. Operators may configure it later; it is not required for Personal-owned repositories.

Router and CircleCI are optional capacity paths; GitHub Actions remains the default. Do not introduce a mandatory standalone runtime or external hosted service. Do not create PATs, App credentials, write tokens, custom task scripts, project-specific workflow variants, or cross-repository execution paths for repository-local tasks. If a release is requested, do not submit it as task-v1 or run an interactive release command through a generic task. First verify the separate release capability, protected release policy/workflow, exact source SHA, independent Environment approval, tag protection, and read-back contract. If the canonical privileged release implementation is absent, report RELEASE_NOT_IMPLEMENTED and do not attempt a write.

If Actions are disabled or unavailable, report that exact blocker; continue only connector-supported GitHub API operations and do not silently execute repository code elsewhere.
