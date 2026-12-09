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

This repository's GitHub template flag is enabled. Create destinations through **Use this template → Create a new repository**. Choose either a Personal account or an Organization; Personal-owned repositories are fully supported and no Organization is required.

After creation, clone the destination and run the initializer from its root:

```bash
gh repo clone OWNER/NEW-REPOSITORY
cd NEW-REPOSITORY
bash scripts/github-repository-bootstrap/initialize-template.sh
bash scripts/github-repository-bootstrap/initialize-template.sh --apply
```

The first invocation previews the changes. The apply invocation discovers the destination repository, default branch, and authenticated numeric user ID; sets that ID as the initial task-v1 trusted actor; updates repository identity and template provenance; and clears copied source verification evidence. It requires a human GitHub `User` with `ADMIN` viewer permission on a non-fork destination. The no-secret Actions path accepts only the Personal repository owner; Organization-owned destinations use the local initializer with an admin account because `GITHUB_TOKEN` cannot verify arbitrary admin collaborators. The script uses GitHub CLI authentication, Git, and Python 3; no third-party Python packages are installed.

Trusted actor IDs gate Task-v1 execution only. They do not restrict ordinary GitHub collaboration, agent-assisted development through normal PRs, or PR merging; those remain controlled by GitHub permissions and rulesets. Add/remove actors through a reviewed PR that updates `.github/agent-policy.json` and `bootstrap-manifest.json` together. The PR changing the allowlist must be authored by an account GitHub identifies with the `OWNER` author association; GitHub permissions and rulesets govern merge rights. Use unique numeric IDs, never usernames or bot identities.

Then replace project-specific README content and review the copied instructions, tests, and workflows. Enable/review Actions, allowed actions, and workflow token permissions. Run `bash scripts/github-repository-bootstrap/bootstrap.sh OWNER/NEW-REPOSITORY` in audit mode; apply settings only after the required PR gate has succeeded on the exact current PR-head SHA.

GitHub copies repository files, not repository administration state. Each destination must independently configure rulesets, branch protection, Actions settings, secrets, variables, environments, App installations, collaborators, Projects, and external CI services. These are destination setup tasks, not Organization prerequisites.

### Optional integrations

The baseline and target-local task-v1 workflow do not depend on Organization Projects or the central Gateway Issue Inbox. Organization Projects v2 (GH-018) is a separate, optional Gateway control-plane capability and is not installed or configured by this template. Central Gateway App-backed operations are also optional and require separate operator-owned configuration.

## Manifest state and migrations

`bootstrap-manifest.json` uses schema v2. `bootstrap-manifest.schema.json` is the current contract; `bootstrap-manifest-v1.schema.json` is retained to validate legacy input before migration. Run `python3 scripts/github-repository-bootstrap/manifest_state.py validate` to validate the current manifest, or `migrate` to preview a v1-to-v2 migration. Migration writes are opt-in (`--write`) and atomic. The migration registry is ordered by source schema version and rejects unknown future versions rather than downgrading them.

The manifest separates desired state, observed state, applied state, and migration history. `observe --repository owner/name` uses the authenticated GitHub CLI to read managed paths at one resolved commit SHA; its output conforms to [the observed snapshot schema](../bootstrap-observed-state.schema.json). `audit --observed <snapshot.json>` produces a deterministic read-only diff. `plan --observed <snapshot.json>` proposes creates only for missing bootstrap-managed paths and reports drift/unreadable conflicts; it never proposes overwriting repository-owned or owner-managed paths. The local `apply --target-root <directory> --write` command materializes only missing bootstrap-managed files from digest-verified source paths after a complete preflight and verifies each write by read-back. It never overwrites existing files, repository-owned paths, owner-managed paths, or drifted content. It does not push or mutate GitHub; remote apply and settings changes remain separate work.
