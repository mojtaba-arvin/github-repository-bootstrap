# Target Repository GitHub Agent Capabilities

## Direct GitHub API operations

Use the connected GitHub integration directly for supported operations. It does not require Actions and does not depend on this gateway.

## Repository-local execution

- Status: `AVAILABLE_VERIFIED`
- Gateway repository: `mojtaba-arvin/github-agent-gateway`
- Pinned gateway commit: `5341146785be34cdf140892a7c965c1099321fc3`
- Target policy: `.github/agent-policy.json`
- Target workflow: `.github/workflows/agent-task.yml`
- Enabled task types: `inspect`, `test`, `build`
- Fixed scripts: `.github/agent-tasks/{inspect,test,build}.sh`

## Verified evidence

- `GATEWAY_REPOSITORY_READABLE`: verified
- `GATEWAY_REF_PINNED`: verified at `5341146785be34cdf140892a7c965c1099321fc3`
- `TARGET_POLICY_PRESENT`: verified
- `TARGET_WORKFLOW_PRESENT`: verified; byte-for-byte identical to the canonical target template at the pinned Gateway revision
- `TARGET_TASK_SCRIPTS_PRESENT`: verified for all three task types
- `TARGET_ACTIONS_ENABLED`: verified by successful target workflow runs
- `TARGET_WORKFLOW_RUN`: run `47683779938`, conclusion `success`
- `END_TO_END_VERIFIED`: verified

The harmless inspect request used request ID `task-20261206-000001`, task type `inspect`, and target commit `d0618b21528c93166e3e0142d08a424a783e7e2c`. Both authorization/ancestry validation and the repository-owned task script completed successfully.

## Security boundaries

- This repository's own Actions workflow executes tasks; no private control repository or central credential is used.
- Task jobs have `contents: read` and receive no secrets.
- Task scripts execute repository code at the requested SHA. Protect policy, workflow, and scripts with PR governance.
- Reruns may execute scripts again; scripts must be idempotent.
- Metadata administration and release publication are not installed as task-v1 capabilities.
- GitHub repository protection/settings remain separate from Gateway execution verification and are not marked applied until the owner bootstrap command completes a fresh read-back.
