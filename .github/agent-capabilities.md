# Target Repository GitHub Agent Capabilities

## Routine direct GitHub API operations

Use the connected GitHub integration for routine Issue/PR collaboration and other non-privileged operations it supports. This does not require Actions and does not depend on the Gateway.

## Privileged repository administration

Check the live central Gateway capability catalog and exact operation registry before any privileged repository-administration mutation. When the user explicitly requests Gateway, or the exact operation is registered and the target is eligible, route the operation through the central Gateway Issue Inbox rather than using a direct connector/API/CLI mutation. This applies to guarded ref deletion, repository metadata/template flags, rulesets, milestones, Environment lifecycle, and workflow dispatch.

The Gateway request must use the exact registered operation and target scope, the user's authenticated actor must be trusted by that Gateway, the target must be installed in its App, and the required permission must be granted. A public Gateway Inbox may receive only positively verified public targets; never submit private, internal, or unknown target identifiers or metadata to a public Gateway. Use an authorized direct integration or a private operator-owned Gateway for private targets.

If an operation is not in the live catalog, report the exact gap and implement a bounded Gateway capability when authorized. Do not route privileged mutations through task-v1 or add target-local privileged workflows, PATs, App credentials, or write-capable task permissions.

## Repository-local execution

- Status: `AVAILABLE_VERIFIED`
- Gateway repository: `mojtaba-arvin/github-agent-gateway`
- Pinned gateway commit: `9c13ed065b9ac961cf64939e85ec7f6cc9a4fa3a` (`.github/agent-gateway.json` `gateway_ref`)
- Target policy: `.github/agent-policy.json` (actor/task allowlist)
- Gateway source config: `.github/agent-gateway.json` (repository and immutable source pin)
- Task workflow source commit: `bootstrap-manifest.gateway.commit` (`05f320f18152351b6c99419df56ac3d06e99b65d`)
- Target workflow: `.github/workflows/agent-task.yml`
- Enabled task types: `inspect`, `test`, `build`
- Fixed scripts: `.github/agent-tasks/{inspect,test,build}.sh`
- Task-script integrity: all three installed scripts match their recorded SHA-256 digests.

The task-v1 workflow runs in this target repository's own GitHub Actions context. It checks out the pinned public Gateway parser as source code, validates the request locally, and runs one fixed task script from the target commit. It is not the central Gateway Issue Inbox or the App-backed cross-repository control plane. It does not send target identifiers or task payloads to the public Gateway service and uses no Gateway App credential, PAT, or cross-repository installation. It can be used by Personal-owned and Organization-owned repositories when their own Actions are enabled and can fetch the public source.

## Central Gateway control plane

The central Gateway Issue Inbox is a separate optional integration. The public upstream Gateway accepts only targets verified as public. Private targets require a private, operator-owned Gateway fork with its own GitHub App and target installation. Never submit private repository identifiers or operational data to an Issue on the public upstream.

Organization Projects v2 (GH-018) is optional and central-only. It requires an Organization-owned Project, a target repository owned by that same Organization, and an App installation grant for Organization Projects. This repository-local task-v1 integration does not depend on GH-018. Organization Projects may be configured separately by an operator when needed; no Organization is required for the baseline.

Router and CircleCI are optional capacity integrations. GitHub Actions remains the default execution path; no standalone runtime or external hosted control plane is required.

## Verified evidence

- `GATEWAY_REPOSITORY_READABLE`: verified
- `GATEWAY_REF_PINNED`: verified at `9c13ed065b9ac961cf64939e85ec7f6cc9a4fa3a` from `.github/agent-gateway.json` `gateway_ref`
- `TARGET_POLICY_PRESENT`: verified
- `TARGET_WORKFLOW_PRESENT`: verified; byte-for-byte identical to the canonical target template at `bootstrap-manifest.gateway.commit` (`05f320f18152351b6c99419df56ac3d06e99b65d`)
- `TARGET_TASK_SCRIPTS_PRESENT`: verified for all three task types
- `TARGET_TASK_SCRIPTS_DIGEST_VERIFIED`: all three installed scripts match their recorded SHA-256 digests
- `TARGET_ACTIONS_ENABLED`: verified by successful target workflow runs
- `TARGET_WORKFLOW_RUN_TEST`: run `47686667308`, request `task-20261206-000004`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success; all 22 unittest cases passed
- `TARGET_WORKFLOW_RUN_INSPECT`: run `47686670657`, request `task-20261206-000005`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success
- `POLICY_CI`: run `47686632674`, target SHA `bbf7d61c8c5a03c432f683eccf84252f58c5f35b`, success
- `END_TO_END_VERIFIED`: verified

The generic build task remains installed and enabled for ecosystem consistency, but this repository does not currently define a distributable build artifact. Its build script therefore fails closed with `UNSUPPORTED_BUILD_LAYOUT`; do not report a successful build until a real build convention is introduced.

## Security boundaries

- This repository's own Actions workflow executes tasks; no central credential is used.
- Task jobs have `contents: read` and receive no secrets.
- Task scripts execute repository code at the requested immutable SHA. Protect policy, workflow, and scripts with PR governance.
- Reruns may execute scripts again; scripts must be idempotent.
- Metadata administration and release publication are not installed as task-v1 capabilities.
- GitHub repository protection/settings remain separate from Gateway execution verification.


## Required central Gateway routing contract

See [Gateway operation routing](../docs/gateway-operation-routing.md) for the executable ChatGPT/GitHub Connector procedure, privacy preflight, asynchronous result handling, and GH-005 request example.

The task-v1 installation recorded above is **not** the central control plane. It cannot perform ref deletion, ruleset changes, repository metadata administration, or other privileged API mutations. Those operations use the operator-configured central Gateway Issue Inbox and its GitHub App. The Gateway is an Issue-based asynchronous workflow, not a native ChatGPT tool or MCP connection.

Before an Inbox write, the agent must resolve the exact operator-configured `GATEWAY_REPOSITORY`, verify the actual visibility of both Gateway and target, confirm the target is installed in the App, and check the exact operation and required permissions in the live registry. Never guess a Gateway repository or send private/internal/unknown target metadata to a public Inbox. If the active GitHub integration cannot create/read Issues in the configured Inbox, report that transport blocker; do not claim Gateway execution or silently substitute a privileged direct mutation.

GH-005 branch deletion is registered as `rest.refs.delete` and requires Contents:write, Administration:read, and Pull requests:read. It accepts `ref: heads/<branch>` and the full expected branch-head SHA; the Gateway rejects default/protected/ruleset-matched branches and branches referenced by open PRs, then verifies absence. GitHub does not provide atomic compare-and-delete, so this retains a documented external race window.

### GH-022 — Gateway instance qualification

- **Operation:** `gateway.instance.qualify` over Gateway Protocol v1.
- **Purpose:** qualify the operator-selected Gateway repository, immutable commit and Skill version, exact target repository, and the target's App installation before a Bootstrap parent consumes Gateway-owned files or performs a later operation.
- **Parameters:** the complete non-secret `instance_config` from `schemas/gateway-instance-config-v1.schema.json` plus an explicit `required_permissions` map. The numeric App ID is identity metadata, not a credential. Never include a token, private key, JWT, installation ID, or actor identity in the request.
- **Verification:** the protected Gateway workflow uses its read-only token for Gateway source reads and its exact-target App installation token for target metadata and `GET /installation/repositories`. The App ID and installation ID come from the protected token-mint action outputs. The operation never calls JWT-only `GET /installation` with an installation token.
- **Result:** require top-level `status: ok` and `data.qualification.status: GATEWAY_INSTANCE_QUALIFIED`; compare the returned Gateway ID/SHA/Skill version, App ID, target ID, installation ID, and explicit permission map. Every failure or mismatch stops the parent flow.
- **Safety:** GET-only; no target Issue, ref, commit, PR, workflow run, settings, or merge is created. A public Gateway qualifies public targets only; private/internal/unknown targets require an explicitly configured private Gateway and never fall back to a public Inbox.
- **Boundary:** qualification is not authorization for a later mutation. The parent still applies its own policy and obtains explicit user intent for high-impact actions.


## Environment lifecycle and Gateway lifecycle Skill (GH-019)

- The minimum App permission map for the documented Environment lifecycle read path includes `Deployments: read` and `Contents: read`; request only the operation-specific minimum.
- Read-back must compare the exact target Environment and workflow metadata, including `updated_at` and the canonical `config_sha256` digest where the operation contract defines it.
- Use the **Canonical Gateway lifecycle Skill** for the supported Environment lifecycle procedure. Privileged operations that are not from the list of direct GitHub Connector actions must be routed through the registered Gateway capability, not approximated with direct connector calls or task-v1.
