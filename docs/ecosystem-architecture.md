# GitHub ecosystem architecture

## Component responsibilities

| Component | Responsibility | Explicit boundary |
|---|---|---|
| Private `commands` | Agent-invoked Skills, private policy orchestration, migration playbooks, and portfolio execution | Not a target runtime, credential store, queue, or runner; target repositories need no access |
| Public project-template payload | Generic starter files in `templates/github-project-template/`, including pinned public policy artifacts | No private Skills, prompts, portfolio lists, or target-specific Gateway pins |
| This repository | Public bootstrap implementation, canonical portable policy source, public template payload, validators, tests, manifest, and operator documentation | Not a private-skill distribution channel, general administrator API, or central execution service |
| `github-agent-gateway` | Public task-v1 parser, schema, and immutable workflow template | Not an arbitrary shell/API proxy, token broker, or cross-repository runner |
| Each target repository | Owns its policy configuration, workflow, task scripts, Issues/comments, Actions runs, and logs | Task jobs receive read-only permissions and no secrets |
| GitHub Rulesets | Enforce PR-only changes, required checks, and branch safety on the default branch | Not a substitute for Gateway task authorization |
| Repository manifest | Records immutable pins, ownership, digests, and observed state | Contains no secrets and grants no permissions |

## Policy distribution model

- This repository is the canonical public source for versioned, target-agnostic engineering policy artifacts under `policies/engineering-baseline/<version>/`.
- The public project-template payload under `templates/github-project-template/` contains byte-identical copies of the policy files, a target-local configuration, and policy-aware Issue/PR/agent guidance.
- The owner-side template publisher must fetch the payload from an immutable commit in this public repository, write the generated template repository, and verify exact file read-back. The publisher must not use a floating `main` ref for policy artifacts.
- New repositories created from the published template are self-contained and do not need access to private `commands`.
- Existing repositories are assessed and migrated by the private, explicitly invoked Engineering Standards Application Skill. It inspects target-local governance and creates additive issue-linked PRs; it never copies private Skills into targets.
- A target's local policy configuration is distinct from the shared baseline. Stronger controls remain in force; unreadable or conflicting policy state fails closed.
- The policy package is descriptive until a target-local validator/template/workflow consumes it. File presence alone is not enforcement.
- Dataset readiness is optional and advisory. It must not be a required product merge check. Commercial export/training requires separate rights-holder authorization.

## Operation routing

1. **GitHub API operations** (supported Issues, comments, files, branches, commits, and PR operations) use the connected GitHub integration directly.
2. **Repository-local execution** (inspect, test, build, and shell-based checks) uses task-v1 in this repository's own Actions workflow. The request is a strict typed envelope; the workflow validates the numeric actor, request, immutable target SHA, and ancestry before executing one fixed repository-owned script.
3. **Repository settings administration** is separate. The owner runs the versioned bootstrap script using an already-authenticated local `gh` session. The task workflow never receives Administration permissions, PATs, App keys, or write credentials.
4. **Privileged Gateway operations** remain limited to the fixed operations implemented in the Gateway control plane. Project v2 management is a central Gateway capability, not a Bootstrap-installed target workflow. Do not infer repository creation, general metadata writes, or releases from task-v1.

## Version and ownership rules

- The Gateway workflow is pinned to immutable commit `5341146785be34cdf140892a7c965c1099321fc3`.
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

- The owner-side publisher now consumes the public template payload from one immutable Bootstrap commit and renders SHA-256 digests for bootstrap-managed policy files. The generated `github-project-template` repository remains `NOT_CREATED` until the owner explicitly approves its visibility and license.
- This repository does not yet publish a versioned bootstrap release or independent recovery archive.
- Actions workflow token settings and classic branch-protection details are not independently readable through the current connected integration; they remain `UNVERIFIED`.
- The generic test task uses the repository-owned `Makefile` target to run the standard-library unittest suite without installing packages.
- The generic build task remains enabled and fails closed because this repository does not produce a distributable build artifact. Do not report build success until a real build convention is introduced.
