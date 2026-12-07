# GitHub Projects v2 integration

## Canonical execution path

Projects v2 provisioning is a separate, explicit opt-in capability. The canonical executor runs in the public Gateway repository:

- Gateway: [mojtaba-arvin/github-agent-gateway](https://github.com/mojtaba-arvin/github-agent-gateway)
- Workflow: [`.github/workflows/projects-v2-app.yml`](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/.github/workflows/projects-v2-app.yml)
- Reviewed implementation pin: `aa7e0211b966ab323d0593face246aa57691625c` (Gateway main SHA used by the successful end-to-end run)
- Request marker: `gateway-project-v2-remote:v1`
- Gateway request issue: [Issue #109](https://github.com/mojtaba-arvin/github-agent-gateway/issues/109)
- Target: `mojtaba-arvin/github-repository-bootstrap`, Issues #19–#27
- Operation: fixed `project.create_and_populate`

The legacy target-local workflow `.github/workflows/projects-v2.yml` has been removed. The target policy `.github/project-v2-policy.json` remains disabled as a fail-closed record (`enabled: false`). Do not restore or use the old target-local workflow.

## Credential custody — mandatory

**The Gateway App private key (`GATEWAY_APP_PRIVATE_KEY`) is configured and consumed only in the `mojtaba-arvin/github-agent-gateway` repository's protected `github-admin` Environment.**

- Bootstrap and every other target repository must never receive the private key, App JWT, or Gateway App installation token.
- The key must not appear in target repository/Environment secrets, variables, files, workflow inputs, task scripts, Issue/comments, artifacts, or logs.
- The Gateway creates its App JWT and mints a fresh one-repository installation token inside its own protected workflow after approval. It uses that token internally to read the requested Bootstrap Issues with `Issues: read`; it does not forward the token to Bootstrap.
- The personal-project credential exception described below is also stored only in Gateway's protected Environment. It is never configured in Bootstrap.
- Standard Gateway task-v1 remains read-only and receives only the target repository's own `GITHUB_TOKEN`.

## Why the existing App is not sufficient for this personal Project

This Project is owned by a personal GitHub user account, not an Organization. The actual installed App permission grant contains repository permissions but no Projects permission. The real App-only `createProjectV2` attempts were denied even after the workflow inherited all installed permissions. Evidence: [Gateway run #47786684605](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/47786684605).

Do not infer that the App can manage a personal Project because GitHub's GraphQL API supports installation tokens in general. Organization Projects permission applies to organization-owned Projects; it does not grant access to this personal user-owned Project.

The verified implementation in [Gateway PR #120](https://github.com/mojtaba-arvin/github-agent-gateway/pull/120) therefore uses a narrowly-scoped hybrid model:

1. Existing GitHub App installation token, scoped to this repository with `Issues: read`, for validating and resolving Issues #19–#27.
2. Classic PAT with **only** the `project` scope for personal Project v2 GraphQL mutations.
3. The PAT is stored only as `GATEWAY_PROJECTS_TOKEN` in Gateway's protected `github-admin` Environment, and is exposed only to the single Apply step that executes fixed Projects GraphQL operations.
4. Preview receives neither credential. Neither credential is copied into Bootstrap, `commands`, task-v1, request bodies, artifacts, or logs.

For an Organization-owned Project, a future explicitly tested configuration may use the App with the appropriate Organization Projects permission. Do not silently change Project ownership or reuse this personal-project assumption.

## Required Gateway Environment state

In `mojtaba-arvin/github-agent-gateway`:

- Existing `GATEWAY_APP_ID` and `GATEWAY_APP_PRIVATE_KEY` remain in the protected `github-admin` Environment only.
- `GATEWAY_PROJECTS_TOKEN` must be a classic PAT with exactly the `project` scope and a short expiration (30 days or less).
- Keep the Environment's owner approval and protected-`main` deployment restriction. Ensure the single-maintainer approval configuration does not deadlock.
- Never put any of these values in Bootstrap.

The project-only credential was configured in Gateway's protected Environment and used successfully in [end-to-end run #47794367779](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/47794367779). The secret value is never exposed in logs or copied into Bootstrap.

## Request format

The exact request is posted as a comment on Gateway Issue #109, not in this Bootstrap repository:

```text
gateway-project-v2-remote:v1
{
  "target_repository": "mojtaba-arvin/github-repository-bootstrap",
  "request_id": "project-20261207-bootstrap-01",
  "title": "Repository Engineering Lifecycle Manager",
  "description": "Plan and deliver the repository engineering lifecycle roadmap.",
  "issue_numbers": [19, 20, 21, 22, 23, 24, 25, 26, 27]
}
```

The current Gateway executor is intentionally allowlisted to this repository and request. It rejects arbitrary repositories, unknown fields, invalid/duplicate Issues, closed Issues, and pull requests.

## Expected Project structure

The executor creates a private user-owned Project v2 and adds all nine requested Issues. It creates these single-select fields if missing:

- **Priority:** P0, P1, P2, P3.
- **Workstream:** Program, E1, E2, E3, E4, E5, E6, E7, E8.

The Project is not linked to the repository's Projects tab. The built-in Status field remains GitHub-managed; the provisioner does not guess Issue priority or status values.

## Operational state

<badge color="success">Operational — Gateway-hosted provisioning verified</badge>

- Gateway implementation: [PR #111](https://github.com/mojtaba-arvin/github-agent-gateway/pull/111)
- Hybrid App + project-only credential correction: [PR #120](https://github.com/mojtaba-arvin/github-agent-gateway/pull/120)
- Gateway private-key custody documentation: [PR #122](https://github.com/mojtaba-arvin/github-agent-gateway/pull/122)
- Defensive Project field-union handling: [PR #124](https://github.com/mojtaba-arvin/github-agent-gateway/pull/124)
- Project field-union read-back query: [PR #126](https://github.com/mojtaba-arvin/github-agent-gateway/pull/126)
- Project field-creation mutation response: [PR #128](https://github.com/mojtaba-arvin/github-agent-gateway/pull/128)
- Successful end-to-end execution and read-back: [run #47794367779](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/47794367779)
- Gateway main SHA used by that run: `aa7e0211b966ab323d0593face246aa57691625c`
- Project: [Repository Engineering Lifecycle Manager](https://github.com/users/mojtaba-arvin/projects/2)
- Project number: `2`; owner: `mojtaba-arvin`; visibility: private
- Issues verified by read-back: **#19, #20, #21, #22, #23, #24, #25, #26, #27** (9/9)
- **Priority** field verified: `P0`, `P1`, `P2`, `P3`
- **Workstream** field verified: `Program`, `E1`, `E2`, `E3`, `E4`, `E5`, `E6`, `E7`, `E8`
- Runtime state: `OPERATIONAL_GATEWAY_REMOTE`
- Target-local privileged workflow: **Removed**
- Target-local policy: **Disabled intentionally**; the only supported execution path is the allowlisted Gateway-hosted workflow. Do not restore or enable a target-local privileged workflow.

The successful run completed the Gateway Apply job. The executor re-read the Project and verified the requested nine Issues and both single-select fields/options before returning success. The built-in Status field remains GitHub-managed. The Project is private and is not linked to the repository's Projects tab.

Credential custody remains unchanged: the Gateway App private key and the project-only PAT remain only in the Gateway repository's protected `github-admin` Environment. Bootstrap receives no Gateway credentials.

