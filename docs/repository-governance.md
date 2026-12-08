# Repository governance and bootstrap state

## Sources of truth

- Branch names: [branch-naming-policy.md](branch-naming-policy.md)
- Commit messages and PR titles: [commit-message-policy.md](commit-message-policy.md)
- Portable engineering contract: [Engineering Baseline v1](../policies/engineering-baseline/v1/README.md)
- Executable checks: `scripts/check_branch_name.py`, `scripts/check_commit_message.py`, and `scripts/check_pr_commits.py`
- Root contribution forms/templates: `.github/ISSUE_TEMPLATE/` and `.github/PULL_REQUEST_TEMPLATE.md`
- Security reporting policy: `SECURITY.md`
- PR aggregate gate: `.github/workflows/policy.yml`
- Agent task authorization: `.github/agent-policy.json`
- Agent task execution: `.github/workflows/agent-task.yml`
- Manifest state and source pins: [bootstrap-manifest.json](../bootstrap-manifest.json), [v2 schema](../bootstrap-manifest.schema.json), and [legacy v1 schema](../bootstrap-manifest-v1.schema.json), and [observed snapshot schema](../bootstrap-observed-state.schema.json)
- Trust boundaries: [ecosystem-architecture.md](ecosystem-architecture.md)

## Portable engineering policy

The public policy package in `policies/engineering-baseline/v1/` defines a target-agnostic baseline for issue quality, PR quality, evidence, architecture decisions, provenance, privacy, and licensing. The root repository is the reusable GitHub template and carries the canonical public policy package under `policies/engineering-baseline/v1/`. New repositories receive these files through GitHub's Use this template flow with a fresh Git history. The destination owner must configure its own trusted actor IDs and GitHub settings; Issues, PRs, rulesets, Actions secrets/variables, App installations, Projects, and releases are not copied.

The package is a policy source, not a GitHub enforcement primitive. Target repositories consume it through policy-aware agent instructions and issue/PR templates, with optional validators added only where the target has a real enforcement mechanism. Preserve stronger local controls. A target must not claim enforcement merely because the policy file exists.

Dataset readiness remains opt-in and advisory; it must never be added to the ordinary product PR gate. Commercial export/training requires separate, explicit rights-holder authorization.


## Using this repository as a template

1. Select **Use this template → Create a new repository** on this repository.
2. Choose a Personal or Organization destination; both are supported.
3. Run `bash scripts/github-repository-bootstrap/initialize-template.sh --apply`. It sets the authenticated operator as the initial task-v1 actor, updates the destination repository identity, and clears source verification evidence.
4. Review and commit `.github/agent-policy.json` and `bootstrap-manifest.json`.
5. Enable Actions and review allowed actions/workflow permissions.
6. Run `scripts/github-repository-bootstrap/bootstrap.sh owner/name` in audit mode. Apply settings only after the exact required check is successful on the PR head.

GitHub copies files, not repository administration state. The destination must separately configure rulesets, branch protections, Actions settings, secrets, variables, environments, App installations, collaborators, Projects, and any external CI services. No Organization is required; Organization-specific capabilities remain optional.

## Manifest state and migrations

`bootstrap-manifest.json` uses schema v2. `bootstrap-manifest.schema.json` is the current contract; `bootstrap-manifest-v1.schema.json` is retained to validate legacy input before migration. Run `python3 scripts/github-repository-bootstrap/manifest_state.py validate` to validate the current manifest, or `migrate` to preview a v1-to-v2 migration. Migration writes are opt-in (`--write`) and atomic. The migration registry is ordered by source schema version and rejects unknown future versions rather than downgrading them.

The manifest separates desired state, observed state, applied state, and migration history. `observe --repository owner/name` uses the authenticated GitHub CLI to read managed paths at one resolved commit SHA; its output conforms to [the observed snapshot schema](../bootstrap-observed-state.schema.json). `audit --observed <snapshot.json>` produces a deterministic read-only diff. `plan --observed <snapshot.json>` proposes creates only for missing bootstrap-managed paths and reports drift/unreadable conflicts; it never proposes overwriting repository-owned or owner-managed paths. The local `apply --target-root <directory> --write` command materializes only missing bootstrap-managed files from digest-verified source paths after a complete preflight and verifies each write by read-back. It never overwrites existing files, repository-owned paths, owner-managed paths, or drifted content. It does not push or mutate GitHub; remote apply and settings changes remain separate work.
