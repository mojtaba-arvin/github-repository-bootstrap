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
- Canonical generic task-script source: `mojtaba-arvin/commands` commit `25ec1d693b8c925dcb2f510def1c7b6362da51be`
- Canonical task-script SHA-256 checks: all three installed scripts match their immutable source digests.

## Verified evidence

- `GATEWAY_REPOSITORY_READABLE`: verified
- `GATEWAY_REF_PINNED`: verified at `5341146785be34cdf140892a7c965c1099321fc3`
- `TARGET_POLICY_PRESENT`: verified
- `TARGET_WORKFLOW_PRESENT`: verified; byte-for-byte identical to the canonical target template at the pinned Gateway revision
- `TARGET_TASK_SCRIPTS_PRESENT`: verified for all three task types
- `TARGET_TASK_SCRIPTS_CANONICAL`: verified against `commands` commit `25ec1d693b8c925dcb2f510def1c7b6362da51be`
- `TARGET_ACTIONS_ENABLED`: verified by successful target workflow runs
- `TARGET_WORKFLOW_RUN_TEST`: run `47686667308`, request `task-20261206-000004`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success; all 22 unittest cases passed
- `TARGET_WORKFLOW_RUN_INSPECT`: run `47686670657`, request `task-20261206-000005`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success
- `POLICY_CI`: run `47686632674`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success
- `END_TO_END_VERIFIED`: verified

The generic build task remains installed and enabled for ecosystem consistency, but this repository does not currently define a distributable build artifact. Its build script therefore fails closed with `UNSUPPORTED_BUILD_LAYOUT`; do not report a successful build until a real build convention is introduced.

## Security boundaries

- This repository's own Actions workflow executes tasks; no private control repository or central credential is used.
- Task jobs have `contents: read` and receive no secrets.
- Task scripts execute repository code at the requested immutable SHA. Protect policy, workflow, and scripts with PR governance.
- Reruns may execute scripts again; scripts must be idempotent.
- Metadata administration and release publication are not installed as task-v1 capabilities.
- GitHub repository protection/settings remain separate from Gateway execution verification.


## GitHub Projects v2 provisioning

- Status: `INSTALLED_DISABLED_PENDING_ENVIRONMENT_AND_TOKEN`
- Gateway source commit: `84920bb83e9c02893266dba8b65f66607291645d`
- Workflow: `.github/workflows/projects-v2.yml`
- Protected policy: `.github/project-v2-policy.json` (`enabled: false`)
- Operation: `project.create_and_populate`
- Required protected Environment: `github-admin`
- Required Environment secret: `GATEWAY_PROJECTS_TOKEN` (classic token scopes: `project`, `public_repo`)
- The workflow is intentionally disabled until the owner verifies required reviewers, Prevent self-review, main-only deployment policy, and secret configuration. No Project creation is claimed by this installation.
