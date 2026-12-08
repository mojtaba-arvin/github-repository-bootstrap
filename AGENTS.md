# Agent guidance

## Repository contribution contract

- Read `docs/branch-naming-policy.md`, `docs/commit-message-policy.md`, and `docs/repository-governance.md` before creating branches, commits, or pull requests.
- Every human-authored task branch must be linked to a real open Issue in this repository and match the canonical pattern in `docs/branch-naming-policy.md`. Validate it with `python3 scripts/check_branch_name.py <branch>` before creating/pushing it.
- Validate each commit message with `python3 scripts/check_commit_message.py --file <message-file>`. Install the local hook with `python3 scripts/install_git_hooks.py`.
- Open a pull request against `main`, include `Closes #NUMBER` in its body, and use a compliant Conventional Commit title. The PR workflow validates the branch name, Issue linkage, title, every commit subject, and policy tests.
- Do not rewrite shared or merged history, force-push, bypass rulesets, weaken checks, or fabricate review/CI evidence.
- Keep documentation and code in English.

## GitHub operations and repository-local execution

Choose the execution path by operation class; do not treat the direct connector, task-v1, and central Gateway as interchangeable.

- **Routine GitHub collaboration:** use the connected GitHub integration for ordinary Issue/PR reads, comments, labels on Issues/PRs, and other routine operations it supports.
- **Privileged repository administration:** check the live central Gateway capability catalog and exact operation registry first. When the user explicitly requests Gateway, or the exact privileged operation is registered and the target is eligible, use the central Gateway Issue Inbox—even if the connected integration exposes a similar mutation. Do not silently substitute a direct connector mutation, raw API call, or owner CLI command. Examples include guarded branch/ref deletion, repository metadata/template flags, rulesets, milestones, Environment lifecycle, and workflow dispatch.
- **Missing Gateway operation:** report the exact missing operation. If the user has authorized extending Gateway, implement and test the bounded central capability; do not emulate it through task-v1 or install a target-local privileged workflow. A direct integration fallback is allowed only when Gateway is ineligible and the user has not required Gateway for that operation, or the user explicitly authorizes that fallback.
- **Repository-local execution:** for inspection, shell, build, and test execution, use this repository's target-local task-v1 workflow when Actions are enabled. First read `.github/agent-capabilities.md` and verify `.github/agent-policy.json` and `.github/workflows/agent-task.yml`; submit only the strict task-v1 envelope to a non-PR Issue or Issue comment, using an enabled fixed task type and an immutable target commit SHA that contains its task script. The task allowlist is exactly `inspect`, `test`, and `build`; the workflow runs inside this target repository's own Actions context with `contents: read` and no secrets. Wait for and verify the exact target Actions run, request ID, target SHA, and result before reporting completion.

The target-local task-v1 workflow checks out pinned public Gateway parser code only; it is not the central Gateway Issue Inbox and does not send target identifiers or task payloads to that public service. It requires no Organization, Gateway App installation, PAT, or cross-repository execution path. The reusable template ships with an empty trusted actor allowlist; each new repository owner must run `scripts/github-repository-bootstrap/initialize-template.sh --apply`, review and commit the resulting policy/manifest changes, before using task-v1.

### Central Gateway privacy and authorization

Use the operator's configured Gateway instance and App; never silently fall back to the public upstream. Independently verify the exact Gateway repository and target visibility before creating a request. The public Gateway Inbox accepts only positively verified public targets. Never submit private, internal, or unknown target identifiers or operational data to a public Gateway; use an authorized direct integration or a private operator-owned Gateway fork with its own App. Verify that the exact target is installed and the operation-specific App permission is granted. Organization Projects (GH-018) is optional and central-only; it requires Organization Projects permission and a target repository owned by the same Organization as the Project.

Router and CircleCI are optional capacity paths; GitHub Actions remains the default. Do not introduce a mandatory standalone runtime or external hosted service. Do not create PATs, App credentials, write tokens, custom task scripts, project-specific workflow variants, or cross-repository execution paths for repository-local tasks. If a release is requested, do not submit it as task-v1 or run an interactive release command through a generic task. First verify the separate release capability, protected release policy/workflow, exact source SHA, approval requirements declared by that release workflow, tag protection, and read-back contract. If the canonical privileged release implementation is absent, report RELEASE_NOT_IMPLEMENTED and do not attempt a write.

If Actions are disabled or unavailable, report that exact blocker; continue only connector-supported routine GitHub operations and central Gateway operations whose own protected Gateway workflows are available. Never execute repository code in another repository as a fallback.
