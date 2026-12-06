# GitHub ecosystem architecture

## Component responsibilities

| Component | Responsibility | Explicit boundary |
|---|---|---|
| `commands` | Canonical skills, policy, bootstrap procedures, and generic task-script source | Not a target runtime, credential store, queue, or runner |
| `github-project-template` | Clean, public-safe starter payload | Does not contain private skills or target-specific Gateway pins |
| This repository | Bootstrap implementation, owner bootstrap script, policy validators, tests, manifest, and operator documentation | Not a general administrator API or central execution service |
| `github-agent-gateway` | Public task-v1 parser, schema, and immutable workflow template | Not an arbitrary shell/API proxy, token broker, or cross-repository runner |
| Each target repository | Owns its policy, workflow, task scripts, Issues/comments, Actions runs, and logs | Task jobs receive read-only permissions and no secrets |
| GitHub Rulesets | Enforce PR-only changes, required checks, and branch safety on the default branch | Not a substitute for Gateway task authorization |
| Repository manifest | Records immutable pins, ownership, digests, and observed state | Contains no secrets and grants no permissions |

## Operation routing

1. **GitHub API operations** (supported Issues, comments, files, branches, commits, and PR operations) use the connected GitHub integration directly.
2. **Repository-local execution** (inspect, test, build, and shell-based checks) uses task-v1 in this repository's own Actions workflow. The request is a strict typed envelope; the workflow validates the numeric actor, request, immutable target SHA, and ancestry before executing one fixed repository-owned script.
3. **Repository settings administration** is separate. The owner runs the versioned bootstrap script using an already-authenticated local `gh` session. The task workflow never receives Administration permissions, PATs, App keys, or write credentials.
4. **Privileged Gateway operations** remain limited to the fixed operations implemented in the Gateway control plane. Do not infer repository creation, general metadata writes, or releases from task-v1.

## Version and ownership rules

- The Gateway workflow is pinned to immutable commit `5341146785be34cdf140892a7c965c1099321fc3`.
- Generic inspect/test/build scripts are sourced from `commands` commit `25ec1d693b8c925dcb2f510def1c7b6362da51be`; their SHA-256 digests are recorded in [bootstrap-manifest.json](../bootstrap-manifest.json).
- `.github/agent-policy.json`, `.github/workflows/agent-task.yml`, and `.github/agent-tasks/{inspect,test,build}.sh` are bootstrap-managed.
- `AGENTS.md`, `Makefile`, project documentation, policy validators, tests, and the owner settings script are repository-owned unless explicitly listed otherwise in the manifest.
- This repository was created directly and was not copied from `github-project-template`. Template provenance is explicitly `NOT_APPLICABLE`, not guessed.
- Upgrades are reviewed against immutable source commits and applied through issue-linked PRs. Stronger existing controls are preserved; conflicting or unreadable state is reported, not weakened.

## Runtime security

- Gateway task jobs use `contents: read` and no secrets.
- The target workflow checks the requested SHA is an ancestor of the protected default branch before running code.
- Task scripts are fixed by task type; requests cannot supply shell commands, paths, URLs, credentials, or arbitrary API calls.
- Task scripts must be idempotent because workflow reruns may repeat execution.
- If target Actions are disabled, repository-local execution is unavailable. Do not relay execution through another repository.
- The manifest is evidence, not an authorization source. GitHub permissions and active rulesets remain the enforcement boundary.

## Current implementation gaps

- This repository does not yet publish a versioned bootstrap release or independent recovery archive.
- Actions workflow token settings and classic branch-protection details are not independently readable through the current connected integration; they remain `UNVERIFIED`.
- The generic test task uses the repository-owned `Makefile` target to run the standard-library unittest suite without installing packages.
- The generic build task remains enabled and fails closed because this repository does not produce a distributable build artifact. Do not report build success until a real build convention is introduced.
