# Repository governance and bootstrap state

## Sources of truth

- Branch names: [branch-naming-policy.md](branch-naming-policy.md)
- Commit messages and PR titles: [commit-message-policy.md](commit-message-policy.md)
- Executable checks: `scripts/check_branch_name.py`, `scripts/check_commit_message.py`, and `scripts/check_pr_commits.py`
- PR aggregate gate: `.github/workflows/policy.yml`
- Agent task authorization: `.github/agent-policy.json`
- Agent task execution: `.github/workflows/agent-task.yml`

## Desired GitHub settings

The authenticated owner bootstrap script is designed to apply and read back the standard baseline:

- protect `main` with an active ruleset;
- require pull requests with zero mandatory approvals;
- require the exact `PR gate` check observed successful on a real PR head;
- block branch deletion and non-fast-forward updates;
- require linear history and resolved review threads;
- configure squash-only merging and automatic head-branch deletion;
- set workflow token defaults to read-only and disallow workflow approval of PRs;
- enable Discussions as the standard bootstrap default;
- introduce no bypass actors.

No setting is considered applied based only on this document or a successful HTTP write. The script must read each affected setting back.

## Current observed baseline (2026-12-06)

- Default branch: `main`; initial HEAD: `d5955e25d613f73e4071ce2c21cddbbb3c444a6e`.
- Repository is public, not archived, and the connected GitHub identity has admin permission.
- The only pre-existing branch is `main`; there were no pre-existing pull requests.
- Ruleset inventory was empty and GitHub reported `main` as unprotected.
- Merge methods allowed: squash, merge commit, and rebase; delete-head-branch is enabled; auto-merge is disabled.
- Discussions were disabled.
- The only historical commit is the signed `Initial commit`; it is preserved.
- Classic branch-protection details and Actions permission endpoints were not readable through the current GitHub integration. Their state remains `UNVERIFIED` until the owner script reads them.

## Honest enforcement and execution states

- `PR gate` is a CI validation context, not a merge control until a fresh active ruleset read confirms it is required on `main`.
- The standard Gateway policy/workflow/scripts are installed by this PR. Actions availability and a successful harmless task run remain `UNVERIFIED`.
- The bootstrap script is not executed merely by merging this PR. It requires the already-authenticated owner GitHub CLI session and an explicit `--apply`.
- Privileged metadata changes and release publication are not part of task-v1 and are not installed here.
