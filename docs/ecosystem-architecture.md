# GitHub ecosystem architecture

## Component responsibilities

| Component | Responsibility | Explicit boundary |
|---|---|---|
| Private `commands` | Agent-invoked Skills, private policy orchestration, migration playbooks, and portfolio execution | Not a target runtime, credential store, queue, or runner; target repositories need no access |
| Public project-template payload | Generic starter files in `templates/github-project-template/`, including pinned public policy artifacts | No private Skills, prompts, portfolio lists, Organization credentials, or target-specific Gateway pins |
| This repository | Public bootstrap implementation, canonical portable policy source, public template payload, validators, tests, manifest, and operator documentation | Not a private-skill distribution channel, general administrator API, or central execution service; not itself the generic project template |
| `github-agent-gateway` | Public task-v1 parser and immutable target-workflow template; optional central Issue Inbox and App-backed operations | Not an arbitrary shell/API proxy, token broker, or cross-repository runner; Organization capabilities are optional |
| Each target repository | Owns its policy configuration, optional task workflow, task scripts, Issues/comments, Actions runs, and logs | Repository-local task jobs run in the target's own Actions with read-only permissions and no secrets |
| GitHub Rulesets | Enforce PR-only changes, required checks, and branch safety on the default branch | Not a substitute for Gateway task authorization |
| Repository manifest | Records immutable pins, ownership, digests, and observed state | Contains no secrets and grants no permissions |

## Policy distribution model

- This repository is the canonical public source for versioned, target-agnostic engineering policy artifacts under `policies/engineering-baseline/<version>/`.
- The public project-template payload under `templates/github-project-template/` contains byte-identical copies of the policy files, a target-local configuration, and policy-aware Issue/PR/agent guidance.
- The owner-side template publisher must fetch the payload from an immutable commit in this public repository, write the generated template repository, and verify exact file read-back. The publisher must not use a floating `main` ref for policy artifacts.
- New repositories created from the published template are self-contained and do not need access to private `commands`.
- The payload is deliberately independent of Gateway, Organization membership, Organization Projects, and Gateway credentials. Operators may add Gateway integrations later according to their own needs and target visibility.
- Existing repositories are assessed and migrated by the private, explicitly invoked Engineering Standards Application Skill. It inspects target-local governance and creates additive issue-linked PRs; it never copies private Skills into targets.
- A target's local policy configuration is distinct from the shared baseline. Stronger controls remain in force; unreadable or conflicting policy state fails closed.
- The policy package is descriptive until a target-local validator/template/workflow consumes it. File presence alone is not enforcement.
- Dataset readiness is optional and advisory. It must not be a required product merge check. Commercial export/training requires separate rights-holder authorization.

## Operation routing

1. **GitHub API operations** (supported Issues, comments, files, branches, commits, and PR operations) use the connected GitHub integration directly when it already provides the required capability.
2. **Repository-local execution** (inspect, test, build, and shell-based checks) may use task-v1 in the target repository's own Actions workflow. The request is a strict typed envelope; the workflow validates the numeric actor, request, immutable target SHA, and ancestry before executing one fixed repository-owned script.
3. **Repository settings administration** is separate. The owner runs the versioned bootstrap script using an already-authenticated local `gh` session. The task workflow never receives Administration permissions, PATs, App keys, or write credentials.
4. **Privileged Gateway operations** remain limited to the fixed operations implemented in the operator's Gateway control plane. Organization Projects v2 (GH-018) is a central, optional Organization-only capability, not a Bootstrap-installed target workflow. It requires an Organization-level Projects App grant and a target repository owned by the same Organization as the Project. Do not infer repository creation, general metadata writes, or releases from task-v1.

## Gateway integration modes and ownership

The target-local task-v1 workflow and the central Gateway Issue Inbox are different execution surfaces:

- **Target-local task-v1:** the workflow runs in the target repository's own GitHub Actions. It checks out the public Gateway parser at an immutable commit, validates the request locally, and runs only a fixed task script from the target commit. It does not create an Issue in the public Gateway repository, send target identifiers or task payloads to the public Gateway Issue Inbox, or use the Gateway App private key. It works for Personal-owned and Organization-owned repositories when their own Actions are enabled and can fetch the public source.
- **Central Gateway Issue Inbox:** an operator runs an independently configured Gateway instance with their own GitHub App. The public upstream Gateway accepts only targets verified as public. A private target must be handled through a private, operator-owned Gateway fork with its own App installation and credentials. Never send private repository identifiers or operational details to an Issue on the public upstream; automated screening is defense-in-depth, not privacy.
- **Organization Projects (GH-018):** this is optional and belongs to the central Gateway control plane. The Project must be Organization-owned, the target repository must belong to that same Organization, and the App installation must have the Organization Projects permission. Personal repositories and user-owned Projects are not substitutes for this scope. Bootstrap does not install a Project workflow, request Organization permissions, or require an Organization.
- **Ownership independence:** the Gateway repository's owner is not the owner of the target repository. Repository-local task-v1 uses an immutable public source pin; central Gateway consumers use their own operator-controlled instance. Moving the upstream Gateway repository into an Organization must not be treated as a reason to move Personal-owned targets.
- **Optional capacity:** GitHub Actions remains the default execution path. Router and CircleCI are optional capacity integrations, not prerequisites; no standalone runtime or paid hosted control plane is required.

## Version and ownership rules

- The target-local Gateway workflow template is sourced from immutable Gateway commit `5341146785be34cdf140892a7c965c1099321fc3`; its parser pin is recorded in `.github/agent-policy.json`.
- Generic inspect/test/build scripts are sourced from `commands` commit `25ec1d693b8c925dcb2f510def1c7b6362da51be`; their SHA-256 digests are recorded in [bootstrap-manifest.json](../bootstrap-manifest.json).
- `.github/agent-policy.json`, `.github/workflows/agent-task.yml`, and `.github/agent-tasks/{inspect,test,build}.sh` are bootstrap-managed.
- `AGENTS.md`, `Makefile`, project documentation, policy validators, tests, and the owner settings script are repository-owned unless explicitly listed otherwise in the manifest.
- This repository was created directly and was not copied from the generated project template. Template provenance is explicitly `NOT_APPLICABLE`, not guessed.
- Upgrades are reviewed against immutable source commits and applied through issue-linked PRs. Stronger existing controls are preserved; conflicting or unreadable state is reported, not weakened.

## Runtime security

- Gateway task jobs use `contents: read` and no secrets.
- The target workflow checks the requested SHA is an ancestor of the protected default branch before running code.
- Task scripts are fixed by task type; requests cannot supply shell commands, paths, URLs, credentials, or arbitrary API calls.
- Task scripts must be idempotent because workflow reruns may repeat execution.
- If target Actions are disabled, repository-local execution is unavailable. Do not relay execution through another repository.
- The manifest is evidence, not an authorization source. GitHub permissions and active rulesets remain the enforcement boundary.

## Current implementation gaps

- The owner-side publisher consumes the public template payload from one immutable Bootstrap commit and renders SHA-256 digests for bootstrap-managed policy files. The generated `github-project-template` repository remains `NOT_CREATED` until the owner explicitly approves its visibility and license.
- This implementation repository is not marked or verified as a GitHub template repository; the generic starter is the separate payload under `templates/github-project-template/`.
- This repository does not yet publish a versioned bootstrap release or independent recovery archive.
- Actions workflow token settings and classic branch-protection details are not independently readable through the current connected integration; they remain `UNVERIFIED`.
- The generic test task uses the repository-owned `Makefile` target to run the standard-library unittest suite without installing packages.
- The generic build task remains enabled and fails closed because this repository does not produce a distributable build artifact. Do not report build success until a real build convention is introduced.
