# Agent guidance

## Repository contribution contract

- Read `docs/branch-naming-policy.md`, `docs/commit-message-policy.md`, and `docs/repository-governance.md` before creating branches, commits, or pull requests.
- Every human-authored task branch must be linked to a real open Issue in this repository and match the canonical pattern in `docs/branch-naming-policy.md`. Validate it with `python3 scripts/check_branch_name.py <branch>` before creating/pushing it.
- Validate each commit message with `python3 scripts/check_commit_message.py --file <message-file>`. Install the local hook with `python3 scripts/install_git_hooks.py`.
- Open a pull request against `main`, include `Closes #NUMBER` in its body, and use a compliant Conventional Commit title. The PR workflow validates the branch name, Issue linkage, title, every commit subject, and policy tests.
- Do not rewrite shared or merged history, force-push, bypass rulesets, weaken checks, or fabricate review/CI evidence.
- Keep documentation and code in English.

## GitHub operations and repository-local execution

Use the connected GitHub integration directly for supported GitHub API operations. For repository inspection, shell, build, and test execution, use the standard public GitHub Agent Gateway installed in this repository by default. First read `.github/agent-capabilities.md` and verify `.github/agent-policy.json` and `.github/workflows/agent-task.yml`; submit only the strict task-v1 envelope to a non-PR Issue or Issue comment, using an enabled fixed task type and an immutable target commit SHA that contains its task script. Wait for and verify the exact target Actions run, request ID, target SHA, and result before reporting completion. The workflow runs in this repository's own GitHub Actions with `contents: read` and no secrets. Do not create PATs, App credentials, write tokens, custom task scripts, project-specific workflow variants, or cross-repository execution paths. If a release is requested, do not submit it as task-v1 or run an interactive release command through a generic task. First verify the separate release capability, protected release policy/workflow, exact source SHA, independent Environment approval, tag protection, and read-back contract. If the canonical privileged release implementation is absent, report RELEASE_NOT_IMPLEMENTED and do not attempt a write.
If Actions are disabled or unavailable, report that exact blocker; continue only connector-supported GitHub API operations and do not silently execute repository code elsewhere.
