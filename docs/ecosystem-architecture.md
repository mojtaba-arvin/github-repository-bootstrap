# GitHub ecosystem architecture

## Bootstrap independence and optional Organization capabilities

The Bootstrap template is Personal-first and does not require, install, or call Organization Projects. Its repository baseline, local governance, settings script, Gateway-orchestrated destination initialization workflow, and optional target-local task-v1 workflow work with Personal-owned repositories. An Organization may be selected as the destination owner, but that is a hosting choice rather than an architectural dependency. GH-018 Organization Projects v2 belongs exclusively to the separately operated Gateway control plane and is opt-in; its acceptance or availability has no bearing on whether Bootstrap can be used as a template.

## Component responsibilities

| Component | Responsibility | Explicit boundary |
|---|---|---|
| This repository | Reusable repository baseline, bootstrap implementation, canonical portable policy and Agent Skill sources, validators, tests, manifest, and operator documentation | Not a general administrator API or central execution service |
| `github-agent-gateway` | Public task-v1 parser and immutable target-workflow template; central Issue Inbox and App-backed operations orchestrate automatic destination initialization | Not an arbitrary shell/API proxy, token broker, or cross-repository runner; Organization Projects remain optional |
| Each target repository | Owns its policy configuration, optional task workflow, initialization workflow, task scripts, Issues/comments, Actions runs, and logs | Repository-local workflows run in the target's own Actions context |
| GitHub Rulesets | Enforce PR-only changes, required checks, and branch safety on the default branch | Not a substitute for Gateway task authorization |
| Repository manifest | Records immutable pins, ownership, digests, and observed state | Contains no secrets and grants no permissions |

## Policy distribution model

- This repository is the canonical public source for versioned, target-agnostic engineering policy artifacts under `policies/engineering-baseline/<version>/`, including the Issue Lifecycle Policy. The policy package is Bootstrap-managed and receives explicit pinned, digest-checked updates through the destination PR path; downstream orchestration may reference this policy but must not maintain a second decision procedure or updater.
- This repository itself is the reusable GitHub template source. Use the GitHub Use this template flow; do not generate or maintain a second template repository.
- New repositories receive the root repository contents with a fresh Git history. GitHub does not copy Issues, PRs, Projects, releases, rulesets, Actions secrets/variables, App installations, collaborators, or external service connections.
- The template defaults the task-v1 trusted actor list to empty. The central Gateway verifies the initiating human's effective `admin` permission on the exact destination using `Metadata: read`, then dispatches the destination-owned initializer. This supports Personal and Organization-owned repositories, including Organization/team-derived admin grants. The destination independently validates both Gateway Issues from the same human, Gateway-injected source Issue/actor identity, current trusted-actor policy, fresh effective-admin result, both successful Apply runs, exact target run/SHA, and the Gateway App dispatcher before enrolling the human actor. The local initializer remains an emergency fallback and does not enroll Organization admins or non-owner Personal admins.
- Organization membership and Organization Projects are optional. An operator may configure Organization-specific capabilities later; the template neither installs them automatically nor forbids their later use.
- Existing repositories are assessed and migrated by an owner-invoked migration workflow. It inspects target-local governance and creates additive issue-linked PRs; it never copies operator-only instructions into targets.
- A target's local policy configuration is distinct from the shared baseline. Stronger controls remain in force; unreadable or conflicting policy state fails closed.
- The policy package is descriptive until a target-local validator/template/workflow consumes it. File presence alone is not enforcement.
- Dataset readiness is optional and advisory. It must not be a required product merge check. Commercial export/training requires separate rights-holder authorization.

## Shared public Agent Skills

- The canonical portable Skills for GitHub operation routing, engineering standards, and engineering evidence are maintained in [`.agents/skills/README.md`](../.agents/skills/README.md).
- Their source files are explicit `bootstrap-managed` paths with SHA-256 digests in the manifest. Shared changes follow the same immutable-source, destination-PR, and destination-CI process as other managed files.
- Consumers reference the public canonical source; they do not maintain a second copy of the shared Skill logic.
- The private or target-specific orchestration layer remains outside this repository. Gateway-specific capability registration and privileged-operation implementation remain owned by the GitHub Agent Gateway.
- Target-local governance and stronger controls remain authoritative.

## Task-v1 trusted actor boundary

- `.github/agent-policy.json` stores a unique list of numeric GitHub user IDs. The list authorizes Task-v1 execution only; it is not a general agent allowlist and does not gate ordinary repository reads, PR-based development, or merges.
- The Gateway initialization workflow binds the human actor to a closed, successful Gateway permission Issue and current Gateway trusted-actor policy. It verifies the effective `admin` result, successful Apply run, App slug, and the actual `github.actor`/`github.actor_id` before accepting the actor. It rejects forks, private targets submitted to a public Gateway, stale default-branch SHAs, mismatched identities, and non-admin permissions.
- Missing, denied, malformed, ambiguous, bot, fork, mismatched, or non-owner Actions identity fails closed. The Actions runtime token identity is never enrolled as the human initiator.
- The initialization workflow's bot-authored PR carries a run/actor marker. The trusted policy validator verifies the matching workflow-dispatch run, successful conclusion, repository owner actor, workflow path, base branch, and exact base SHA before accepting that bot PR's actor-list change.
- Subsequent additions/removals are policy changes: update the policy and manifest allowlists together in an issue-linked PR. The PR author must have GitHub's `OWNER` association or the verified initialization-bot attestation. Keep actor IDs unique and numeric.
- GitHub repository permissions and active rulesets continue to govern ordinary collaboration and PR merging; trusted actor membership is only an additional Task-v1 execution check.

## Operation routing

1. **GitHub API operations** (supported Issues, comments, files, branches, commits, and PR operations) use the connected GitHub integration directly when it already provides the required capability.
2. **Destination initialization:** the agent submits a request to the central Gateway Issue Inbox. Gateway verifies the human requester's effective `admin` permission and dispatches `.github/workflows/initialize-template.yml` at the exact current default-branch SHA. The workflow runs on the destination's Actions Runner, validates the Gateway attestation and shared initializer core, then opens a dedicated issue-linked PR. Gateway orchestrates and verifies; it does not run the initializer itself. The optional `preview_only` input performs validation without creating repository objects.
3. **Repository-local execution** (inspect, test, build, and shell-based checks) may use task-v1 in the target repository's own Actions workflow. The request is a strict typed envelope; the workflow validates the numeric actor, request, immutable target SHA, and ancestry before executing one fixed repository-owned script.
4. **Repository settings administration** is separate. The owner runs the versioned bootstrap script using an already-authenticated local `gh` session. The task workflow never receives Administration permissions, PATs, App keys, or write credentials.
5. **Privileged Gateway operations** remain limited to the fixed operations implemented in the operator's Gateway control plane. Organization Projects v2 (GH-018) is a central, optional Organization-only capability, not a Bootstrap-installed target workflow. It requires an Organization-level Projects App grant and a target repository owned by the same Organization as the Project. Do not infer repository creation, general metadata writes, or releases from task-v1.

## Gateway integration modes and ownership

The target-local task-v1 workflow and the central Gateway Issue Inbox are different execution surfaces:

- **Target-local task-v1:** the workflow runs in the target repository's own GitHub Actions. It checks out the public Gateway parser at an immutable commit, validates the request locally, and runs only a fixed task script from the target commit. It does not create an Issue in the public Gateway repository, send target identifiers or task payloads to the public Gateway Issue Inbox, or use the Gateway App private key. It works for Personal-owned and Organization-owned repositories when their own Actions are enabled and can fetch the public source.
- **Central Gateway Issue Inbox:** an operator runs an independently configured Gateway instance with their own GitHub App. The public upstream Gateway accepts only targets verified as public. A private target must be handled through a private, operator-owned Gateway fork with its own App installation and credentials. Never send private repository identifiers or operational details to an Issue on the public upstream; automated screening is defense-in-depth, not privacy.
- **Organization Projects (GH-018):** this is optional and belongs to the central Gateway control plane. The Project must be Organization-owned, the target repository must belong to that same Organization, and the App installation must have the Organization Projects permission. Personal repositories and user-owned Projects are not substitutes for this scope. The baseline does not configure Organization Projects automatically. Operators may configure the optional capability later when the Project, target repository, and App permissions satisfy the Gateway contract.
- **Ownership independence:** the Gateway repository's owner is not the owner of the target repository. Repository-local task-v1 uses an immutable public source pin; central Gateway consumers use their own operator-controlled instance. Moving the upstream Gateway repository into an Organization must not be treated as a reason to move Personal-owned targets.
- **Optional capacity:** GitHub Actions remains the default execution path. Router and CircleCI are optional capacity integrations, not prerequisites; no standalone runtime or paid hosted control plane is required.

## Version and ownership rules

- The target-local Gateway workflow template is sourced from immutable Gateway commit `5341146785be34cdf140892a7c965c1099321fc3`; its parser pin is recorded in `.github/agent-policy.json`.
- Generic inspect/test/build scripts are integrity-checked against the SHA-256 digests recorded in [bootstrap-manifest.json](../bootstrap-manifest.json).
- `.github/agent-policy.json`, `.github/workflows/agent-task.yml`, `.github/workflows/initialize-template.yml`, and `.github/agent-tasks/{inspect,test,build}.sh` are bootstrap-managed.
- `AGENTS.md`, `Makefile`, project documentation, policy validators, tests, and the owner settings script are repository-owned unless explicitly listed otherwise in the manifest.
- This repository is itself the template source. New repositories record their own creation provenance and replace source-repository-specific manifest values during onboarding.
- Upgrades are reviewed against immutable source commits and applied through issue-linked PRs. Stronger existing controls are preserved; conflicting or unreadable state is reported, not weakened.

## Runtime security

- The initialization workflow is dispatched only by the configured Gateway App after a fresh effective-admin permission check. The destination verifies the paired Gateway Issues, authenticated human identity, exact App dispatcher, and exact run SHA; its separate read-only and write-enabled jobs receive only the permissions needed to validate and create one Issue, one branch, and one PR.
- The initialization workflow never pushes to the default branch, never runs arbitrary user-supplied commands, and never needs a PAT, App key, Gateway installation, or local workstation authentication.
- The initialization workflow serializes runs, previews before writes, reuses an existing open initialization Issue/PR on retry, and refuses unexpected branch file changes.
- Gateway task jobs use `contents: read` and no secrets.
- The target task workflow checks the requested SHA is an ancestor of the protected default branch before running code.
- Task scripts are fixed by task type; requests cannot supply shell commands, paths, URLs, credentials, or arbitrary API calls.
- Task scripts must be idempotent because workflow reruns may repeat execution.
- If target Actions are disabled or token permissions are restricted, repository-local execution is unavailable. Do not relay execution through another repository.
- The manifest is evidence, not an authorization source. GitHub permissions and active rulesets remain the enforcement boundary.

## Current implementation gaps

- GitHub template creation does not copy repository administration settings. Every destination must configure its own rulesets, branch protections, Actions permissions, secrets, App installations, and access grants.
- This repository does not yet publish a versioned bootstrap release or independent recovery archive.
- Actions workflow token settings and classic branch-protection details are not independently readable through the current connected integration; they remain `UNVERIFIED`.
- The generic test task uses the repository-owned `Makefile` target to run the standard-library unittest suite without installing packages.
- The generic build task remains enabled and fails closed because this repository does not produce a distributable build artifact. Do not report build success until a real build convention is introduced.
