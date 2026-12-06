# Target Repository GitHub Agent Capabilities

## Direct GitHub API operations

Use the connected GitHub integration directly for supported operations. It does not require Actions and does not depend on this gateway.

## Repository-local execution

- Status: `PENDING_POST_MERGE_CANONICAL_SCRIPT_VERIFICATION`
- Gateway repository: `mojtaba-arvin/github-agent-gateway`
- Pinned gateway commit: `5341146785be34cdf140892a7c965c1099321fc3`
- Target policy: `.github/agent-policy.json`
- Target workflow: `.github/workflows/agent-task.yml`
- Enabled task types: `inspect`, `test`, `build`
- Fixed scripts: `.github/agent-tasks/{inspect,test,build}.sh`
- Canonical generic task-script source: `mojtaba-arvin/commands` commit `25ec1d693b8c925dcb2f510def1c7b6362da51be`

## Historical verified evidence

- Gateway inspect request `task-20261206-000001`: run `47683779938`, target SHA `d0618b21528c93166e3e0142d08a424a783e7e2c`, success.
- Gateway test request `task-20261206-000002`: run `47684168680`, target SHA `6d5553ffe20ee05ffcaccdeab1bbd31739e71b35`, success.
- Repository policy run `47683964312`: `PR gate` success on `6d5553ffe20ee05ffcaccdeab1bbd31739e71b35`.
- Active ruleset: `standard-main-governance` (ID `28880281`), target exclusively `main`, no bypass actors, requires strict `PR gate`, PR-only changes, deletion/non-fast-forward protection, and linear history.

The task runner itself is verified. The canonical generic task scripts are being reconciled in this PR; do not mark the updated script set `AVAILABLE_VERIFIED` until a harmless post-merge task run succeeds at the merged commit.

## Security boundaries

- This repository's own Actions workflow executes tasks; no private control repository or central credential is used.
- Task jobs have `contents: read` and receive no secrets.
- Task scripts execute repository code at the requested immutable SHA. Protect policy, workflow, and scripts with PR governance.
- Reruns may execute scripts again; scripts must be idempotent.
- Metadata administration and release publication are not installed as task-v1 capabilities.
- GitHub repository protection/settings remain separate from Gateway execution verification.
