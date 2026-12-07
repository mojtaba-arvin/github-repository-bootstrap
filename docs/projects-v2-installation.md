# Projects v2 installation in github-repository-bootstrap

## Installed capability

This repository carries the Gateway Projects v2 workflow from immutable Gateway commit `bdea40d7996a4f5482228d0d40d0d572965ac161`.

- Workflow: `.github/workflows/projects-v2.yml`
- Protected policy: `.github/project-v2-policy.json`
- Request marker: `agent-project-v2:v1`
- Operation: `project.create_and_populate`
- Source: [Gateway Projects v2 implementation](https://github.com/mojtaba-arvin/github-agent-gateway/tree/bdea40d7996a4f5482228d0d40d0d572965ac161)

The workflow is installed **disabled**. The protected policy has `enabled: false`; therefore issue/comment events cannot provision a project until the Gateway App-authenticated execution path is implemented and verified.

## Authentication decision (supersedes the original PAT instructions)

The original PR #98 implementation used a PAT for personal-account Projects. The corrected architecture keeps the existing GitHub App as the repository identity and uses a narrowly-scoped project-only PAT solely for personal Project v2 GraphQL mutations. The PAT is stored in Gateway, never in this consuming repository.

The account already has the GitHub App (App ID `6081322`) installed across its repositories. The App installation token is used only for Bootstrap Issue reads. GitHub's installed permission grant contains repository permissions but no Projects permission, and the real user-owned `createProjectV2` operation was denied even when the token inherited all installed permissions. The PAT is used only for personal Project v2 GraphQL operations.

Gateway's App-only executor was merged in [PR #111](https://github.com/mojtaba-arvin/github-agent-gateway/pull/111), but real runs confirmed the App installation cannot create a personal user-owned Project. The installed permission map and repeated denial are recorded in [run #47786684605](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/47786684605). The corrected hybrid executor was merged in [PR #120](https://github.com/mojtaba-arvin/github-agent-gateway/pull/120): App installation token for repository Issue reads; project-only PAT for personal Project GraphQL. No Project was created during the App-only tests.

Security requirements:
- Keep the App private key only in the Gateway's existing protected secret store/runtime.
- Never expose the private key, installation token, or project PAT to this consuming repository's workflow, Preview job, PR code, issue comments, artifacts, or logs.
- Mint a fresh, one-repository Issues:read installation token for each protected Apply; do not persist it.
- Expose the project-only PAT only to the protected GraphQL execution step; never use it for repository API calls.
- Preserve read-only Preview, owner-approved Apply, source-event revalidation, digest binding, and replay protection.
- Fail closed if the existing App installation cannot perform any required user-owned Projects v2 GraphQL operation.

## Required owner setup

1. Keep the Gateway repository's `github-admin` Environment as the approval boundary for Apply.
2. Restrict Gateway deployments to protected `main` and ensure the single-maintainer approval configuration does not deadlock.
3. Create a classic PAT with only the `project` scope and a short expiration (30 days or less).
4. Store it as `GATEWAY_PROJECTS_TOKEN` in the Gateway repository's protected `github-admin` Environment. Do not store it in Bootstrap.
6. Gateway PR #120 implements the hybrid credential split. After the Gateway Environment secret is configured, rerun the real Bootstrap operation and require successful private Project creation, issue addition, field creation, and read-back before marking this capability operational.
7. Keep `.github/project-v2-policy.json` at `enabled: false` until the hybrid flow passes end-to-end. The canonical execution path is Gateway-hosted; the legacy target-local workflow remains disabled and must not be used.

## Request format

```text
agent-project-v2:v1
{
  "schema_version": 1,
  "request_id": "project-20261207-bootstrap-01",
  "operation": "project.create_and_populate",
  "title": "Repository Engineering Lifecycle Manager",
  "description": "Plan and deliver the repository engineering lifecycle roadmap.",
  "issue_numbers": [19, 20, 21, 22, 23, 24, 25, 26, 27]
}
```

Only open, non-PR Issues in this repository are accepted, with a maximum of 50 Issue numbers. Preview binds the request to the current default-branch SHA, actor/event, policy SHA, and resolved Issue node IDs.

## Provisioned board structure

The workflow creates a private user-owned Project v2, adds the requested Issues from this repository, and creates the following single-select fields when missing. The Project itself is not linked to the repository's Projects tab:

- Priority: P0, P1, P2, P3.
- Workstream: Program, E1, E2, E3, E4, E5, E6, E7, E8.

It does not guess priority or status values. Those remain project-management decisions.

## Operational state

- Gateway source pin: `bdea40d7996a4f5482228d0d40d0d572965ac161`
- Workflow SHA-256: `e536dd7b1701dc1573193cb004209465fc6722a08566888da8ff73a8c11aefb6`
- Policy SHA-256: `685582f0fef21841220a289c9b2c4984215195128bfa94810e04f12b1e72909e`
- Gateway App-auth implementation: [#109](https://github.com/mojtaba-arvin/github-agent-gateway/issues/109)
- Gateway App workflow: [projects-v2-app.yml](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/.github/workflows/projects-v2-app.yml)
- Gateway implementation: [PR #111](https://github.com/mojtaba-arvin/github-agent-gateway/pull/111)
- Hybrid App + project-only credential implementation: [PR #120](https://github.com/mojtaba-arvin/github-agent-gateway/pull/120)
- App-only permission diagnostic: [run #47786684605](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/47786684605)
- Runtime state: `HYBRID_AUTH_PENDING_GATEWAY_PROJECTS_TOKEN_AND_E2E_VERIFICATION`

The Project has not been created. Do not enable the policy or claim provisioning until the hybrid App + project-only PAT path passes real end-to-end read-back.
