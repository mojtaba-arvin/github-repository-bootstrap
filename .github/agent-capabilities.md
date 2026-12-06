# Target Repository GitHub Agent Capabilities

## Direct GitHub API operations

Use the connected GitHub integration directly for supported operations. It does not require Actions and does not depend on this gateway.

## Repository-local execution

- Status: `UNVERIFIED`
- Gateway repository: `mojtaba-arvin/github-agent-gateway`
- Pinned gateway commit: `5341146785be34cdf140892a7c965c1099321fc3`
- Target policy: `.github/agent-policy.json`
- Target workflow: `.github/workflows/agent-task.yml`
- Enabled task types: `inspect`, `test`, `build`
- Fixed scripts: `.github/agent-tasks/{inspect,test,build}.sh`

The standard files are installed in this PR. Actions availability and a harmless end-to-end task run have not yet been verified. Do not change status to `AVAILABLE_VERIFIED` until the exact target workflow run, request ID, target SHA, conclusion, and output have been read back.

## Request and audit

- Submit a new Issue or comment on an existing non-PR Issue using the exact `agent-task:v1` envelope.
- Authorized numeric actor IDs are maintained in `.github/agent-policy.json`.
- Trusted actor ID: `6056661`
- Request ID: not yet submitted
- Workflow run ID: not yet observed
- Target commit SHA: not yet verified for a completed task
- Run conclusion and result: `UNVERIFIED`

## Security boundaries

- This repository's own Actions workflow executes tasks; no private control repository or central credential is used.
- Task scripts receive no secrets and have read-only repository permissions.
- Task scripts execute repository code at the requested SHA. Protect policy, workflow, and scripts with PR governance.
- Reruns may execute scripts again; scripts must be idempotent.
- If Actions are disabled, status is `NOT_ENABLED`; do not route execution through another repository.
- Metadata administration and release publication are not installed as task-v1 capabilities.
