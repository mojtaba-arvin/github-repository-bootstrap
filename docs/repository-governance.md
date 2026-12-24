# Repository governance and bootstrap state

## Sources of truth

- Branch names: [branch-naming-policy.md](branch-naming-policy.md)
- Commit messages and PR titles: [commit-message-policy.md](commit-message-policy.md)
- Portable engineering contract: [Engineering Baseline v1](../policies/engineering-baseline/v1/README.md)
- Issue lifecycle decisions: [ISSUE-LIFECYCLE.md](../policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md)
- Executable checks: `scripts/check_branch_name.py`, `scripts/check_commit_message.py`, and `scripts/check_pr_commits.py`
- Root contribution forms/templates: `.github/ISSUE_TEMPLATE/` and `.github/PULL_REQUEST_TEMPLATE.md`
- Security reporting policy: `SECURITY.md`
- PR aggregate gate: `.github/workflows/policy.yml`
- Agent task authorization: `.github/agent-policy.json`
- Agent task execution: `.github/workflows/agent-task.yml`
- Template initialization: `.github/workflows/initialize-template.yml` and `scripts/github-repository-bootstrap/initialize-template-ci.sh`
- Manifest state and source pins: [bootstrap-manifest.json](../bootstrap-manifest.json), [v2 schema](../bootstrap-manifest.schema.json), and [legacy v1 schema](../bootstrap-manifest-v1.schema.json), and [observed snapshot schema](../bootstrap-observed-state.schema.json)
- Trust boundaries: [ecosystem-architecture.md](ecosystem-architecture.md)
- Repository administration lifecycle: [repository-administration-reconciliation.md](architecture/repository-administration-reconciliation.md)

## Portable engineering policy

The public policy package in `policies/engineering-baseline/v1/` defines a target-agnostic baseline for issue quality, PR quality, evidence, architecture decisions, provenance, privacy, and licensing. The root repository is the reusable GitHub template and carries the canonical public policy package under `policies/engineering-baseline/v1/`. New repositories receive these files through GitHub's Use this template flow with a fresh Git history. The destination owner must configure its own trusted actor IDs and GitHub settings; Issues, PRs, rulesets, Actions secrets/variables, App installations, Projects, and releases are not copied.

The package is a policy source, not a GitHub enforcement primitive. Target repositories consume it through policy-aware agent instructions and issue/PR templates, with optional validators added only where the target has a real enforcement mechanism. Preserve stronger local controls. A target must not claim enforcement merely because the policy file exists.

GitHub template creation does not copy repository administration state. After the exact initialization PR-head `PR gate` succeeds, a repository administrator must run `scripts/github-repository-bootstrap/bootstrap.sh OWNER/REPOSITORY --apply --required-check-context "PR gate" --verified-check-sha FULL_40_CHARACTER_PR_HEAD_SHA` from an administrator-authenticated Bootstrap checkout. The reconciler installs the canonical all-branches naming Ruleset, protected semantic-version tag Ruleset, and main governance Ruleset, then verifies each by GET read-back. Missing Administration:write, conflicting existing rulesets, or failed read-back is a hard blocked/partial result. A file PR, validator, or template copy is not evidence that these GitHub controls are active.

Dataset readiness remains opt-in and advisory; it must never be added to the ordinary product PR gate. Commercial export/training requires separate, explicit rights-holder authorization.

## Using this repository as a template

This repository's GitHub template flag is enabled. Create destinations through **Use this template → Create a new repository**. Choose either a Personal account or an Organization; Personal-owned repositories are fully supported and no Organization is required.

After creation, the agent submits an initialization request through the configured central Gateway. Gateway authenticates the human requester, verifies effective `admin` permission on the exact destination using the collaborator-permission endpoint (`Metadata: read`), and dispatches the destination-owned **Initialize template repository** workflow at the exact current default-branch SHA. The destination validates the same human author across the fresh permission Issue and dispatch Issue, Gateway-injected source Issue/actor context, trusted-actor policy, both successful Gateway Apply runs, the 15-minute permission freshness window, exact target run/SHA, and Gateway App identity before creating/reusing an initialization Issue and issue-linked PR. It never pushes to the default branch. No local clone, local `gh auth`, or manual Actions dispatch is required. `preview_only=true` performs the same authorization and validation without creating an Issue, branch, or PR.

The standard Gateway path supports both Personal and Organization-owned destinations. It checks the initiating human's effective repository permission through `GET /repos/{owner}/{repo}/collaborators/{username}/permission` using the Gateway App installation token with only `Metadata: read`; GitHub's response includes permissions inherited from repository, team, Organization, and enterprise grants. The destination independently verifies the successful Gateway result and exact App dispatcher identity. The local initializer remains an emergency fallback and preserves the actor allowlist for Organization admins and non-owner Personal admins. GitHub Actions must be enabled, the Gateway App must be installed on the destination, and the destination must permit the required job token permissions. These settings and App installations are not copied from the template.

The destination workflow runs on the target repository's own Actions Runner. Its validation job is read-only; a separate write-enabled job revalidates the Gateway attestation and exact default-branch SHA before creating an issue-linked initialization branch and PR. The workflow is idempotent: it previews before creating an Issue, reuses the open initialization Issue/branch/PR on retries, serializes concurrent runs, and exits without writes when the destination is already initialized. Gateway performs orchestration and role verification; it does not run the initializer code on a central runner.

Trusted actor IDs gate Task-v1 execution only. They do not restrict ordinary GitHub collaboration, agent-assisted development through normal PRs, or PR merging; those remain controlled by GitHub permissions and rulesets. Add/remove actors through a reviewed PR that updates `.github/agent-policy.json` and `bootstrap-manifest.json` together. The PR author must have GitHub's `OWNER` association, or be the bot PR created by a successful Gateway-dispatched initialization workflow whose Gateway permission Issue, human actor ID, App identity, Apply run, base branch, and exact base SHA are independently verified. Use unique numeric IDs, never usernames or bot identities.

Then replace project-specific README content and review the copied instructions, tests, and workflows. Enable/review Actions, allowed actions, and workflow token permissions. Run `bash scripts/github-repository-bootstrap/bootstrap.sh OWNER/NEW-REPOSITORY` in audit mode; apply settings only after the required PR gate has succeeded on the exact current PR-head SHA.

GitHub copies repository files, not repository administration state. Bootstrap therefore records repository administration separately in `repository_administration` (schema contract v1): desired settings, observed settings/ruleset status, and reconciliation evidence. The baseline requires Auto-merge and delete-branch-on-merge enabled while preserving existing merge methods and rulesets. Adoption Preview remains read-only; after the adoption PR is merged, a separate administrator-authorized reconciliation checks the target settings and uses the configured Gateway GH-024 operation for Auto-merge only when the exact deployed handler, permission, and compatibility are verified. A missing permission or unreadable ruleset is recorded as `FORBIDDEN`/`UNKNOWN`, never treated as success. Each destination must still independently configure Actions settings, secrets, variables, environments, App installations, collaborators, Projects, and external CI services. These are destination setup tasks, not Organization prerequisites.

## Optional integrations

The repository baseline and target-local task-v1 workflow do not depend on Organization Projects. Automatic no-touch destination initialization does require the configured central Gateway Issue Inbox and its App installation on the target. Organization Projects v2 (GH-018) remains a separate, optional Gateway control-plane capability and is not installed or configured by this template.

## Manifest state and migrations

`bootstrap-manifest.json` uses schema v2. `bootstrap-manifest.schema.json` is the current contract; `bootstrap-manifest-v1.schema.json` is retained to validate legacy input before migration. Run `python3 scripts/github-repository-bootstrap/manifest_state.py validate` to validate the current manifest, or `migrate` to preview a v1-to-v2 migration. Migration writes are opt-in (`--write`) and atomic. The migration registry is ordered by source schema version and rejects unknown future versions rather than downgrading them.

The manifest separates desired state, observed state, applied state, and migration history. `observe --repository owner/name` uses the authenticated GitHub CLI to read managed paths at one resolved commit SHA; its output conforms to [the observed snapshot schema](../bootstrap-observed-state.schema.json). `audit --observed <snapshot.json>` produces a deterministic read-only diff. `plan --observed <snapshot.json>` proposes creates only for missing bootstrap-managed paths and reports drift/unreadable conflicts; it never proposes overwriting repository-owned or owner-managed paths. The local `apply --target-root <directory> --write` command materializes only missing bootstrap-managed files from digest-verified source paths after a complete preflight and verifies each write by read-back. It never overwrites existing files, repository-owned paths, owner-managed paths, or drifted content. It does not push or mutate GitHub; remote apply and settings changes remain separate work.


## Central Gateway operation routing

The installed target-local task-v1 workflow is deliberately read-only and limited to inspect/test/build. Privileged GitHub API operations are separate central Gateway capabilities; they are not added as target-local privileged workflows. Agents must follow [Gateway operation routing](gateway-operation-routing.md), resolve the operator-configured Gateway repository, verify Gateway/target visibility before submission, check the live operation registry, and verify the correlated terminal result. The Gateway App is installed on each target repository as an external GitHub App installation; its credentials remain only in the Gateway repository and are not copied by template creation.
