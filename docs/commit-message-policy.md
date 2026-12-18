# Commit message policy

## Canonical header

Use this Conventional Commit header:

```text
<type>(<optional-scope>)<optional-breaking-marker>: <lowercase summary>
```

The deterministic header grammar is:

```regex
^(feat|fix|docs|test|refactor|perf|build|ci|chore|revert)(\([a-z0-9]+(-[a-z0-9]+)*\))?(!)?: [a-z0-9][a-z0-9 ,:'"/().+=_-]*$
```

Allowed types are exactly `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, and `revert`. Scope is optional and, when present, must be lowercase kebab-case. The subject must be at most 100 characters and must not end in a period. The validator permits canonical capitalization only for the approved product name `GitHub` and acronym `API`.

Avoid vague subjects such as `updates`, `work`, `misc`, `fix stuff`, and `WIP`. Use `!` for a breaking change and include a non-empty `BREAKING CHANGE:` footer explaining incompatibility and migration impact.

A generated Git merge commit beginning with `Merge ` is accepted only when GitHub confirms that the commit has at least two parents. There is no blanket bot exception.

## Enforcement

Agent-authored commits have a mandatory **pre-creation gate**: before invoking local Git, GitHub Connector, Gateway, REST/GraphQL, automation, or any other commit-creation surface, validate the exact complete proposed message with the target repository's canonical validator. If validation is unavailable or fails, stop before creating the commit or proceeding to push/PR mutation. The exact text validated must be the text submitted. This is an agent execution contract, not a second syntax validator; see the root `AGENTS.md` and `.agents/skills/commit-message-audit/SKILL.md`.

- `scripts/check_commit_message.py` is the deterministic source of truth.
- `scripts/install_git_hooks.py` installs an advisory native `commit-msg` hook without overwriting an existing hook.
- `scripts/check_pr_commits.py` validates the PR title and every commit subject using complete paginated GitHub API enumeration; it fails closed on API and pagination errors.
- `.github/workflows/policy.yml` runs policy tests, validates branch and Issue linkage, validates the PR title and all commits, and emits the aggregate `PR gate`.
- The PR workflow explicitly includes the `edited` activity so title edits are revalidated. It also runs on new commits and reopened PRs.

The validator checks deterministic syntax, allowed types, scope, length, punctuation, generic subjects, and breaking-change footer structure. Whether a sentence is genuinely imperative or meaningful remains editorial guidance, not a false machine-verifiable claim.

## Merge strategy and enforcement boundary

The intended merge strategy is squash. The bootstrap script configures squash-only merging and preserves the GitHub setting that uses the PR title as the squash commit title. The PR title and every PR commit subject are both validated.

The local hook is advisory and can be bypassed. PR CI validates after a PR exists; it does not prevent arbitrary ref creation. The aggregate `PR gate` becomes a merge control only after the active `main` ruleset requires that exact successful check context. Until the bootstrap script has applied the ruleset and a fresh read-back confirms it, required-at-merge enforcement is `UNVERIFIED`.

The historical initial commit subject `Initial commit` is preserved and is not rewritten. This policy applies prospectively.
