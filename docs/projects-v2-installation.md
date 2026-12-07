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

The original PR #98 implementation required a classic PAT in the consuming repository's `github-admin` Environment. That is not the accepted long-term architecture and must not be provisioned.

The account already has the GitHub App (App ID `6081322`) installed across its repositories. Projects v2 GraphQL supports GitHub App installation access tokens as well as classic PATs. The Gateway must mint a short-lived installation access token at Apply runtime, using its existing App identity and protected private key. The installation token must never be stored as a long-lived Environment secret.

Gateway implementation and real-permission verification are tracked in [github-agent-gateway #109](https://github.com/mojtaba-arvin/github-agent-gateway/issues/109).

Security requirements:
- Keep the App private key only in the Gateway's existing protected secret store/runtime.
- Never expose the private key or installation token to this consuming repository's workflow, Preview job, PR code, issue comments, artifacts, or logs.
- Do not create or use a classic PAT or fine-grained PAT as a fallback.
- Mint a fresh, narrowly scoped installation token for each protected Apply; do not persist it.
- Preserve read-only Preview, owner-approved Apply, source-event revalidation, digest binding, and replay protection.
- Fail closed if the existing App installation cannot perform any required user-owned Projects v2 GraphQL operation.

## Required owner setup

1. Keep the `github-admin` Environment as the approval boundary for the Apply operation.
2. Restrict deployments to the protected `main` branch.
3. For this single-maintainer personal repository, `prevent_self_review=false` is required unless another authorized reviewer is configured; otherwise provisioning would deadlock.
4. Do **not** create `GATEWAY_PROJECTS_TOKEN` and do not create a PAT for this capability.
5. Wait for Gateway #109 to implement and verify App installation-token execution and the Gateway-to-Gateway invocation contract.
6. Only after that implementation is merged and a real private user-owned Project v2 end-to-end test passes, update this workflow/template to remove the obsolete PAT dependency.
7. Keep `.github/project-v2-policy.json` at `enabled: false` until the replacement path is installed and verified.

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
- Runtime state: `INSTALLED_DISABLED_PENDING_GATEWAY_APP_AUTH_AND_E2E_VERIFICATION`

The Project has not been created. Do not enable the policy or claim provisioning until the App-authenticated path passes real end-to-end read-back.
