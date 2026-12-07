# Projects v2 installation in github-repository-bootstrap

## Installed capability

This repository carries the Gateway Projects v2 workflow from immutable Gateway commit `031b5c726ae111369a7f9fbd03f9dc7f37600fbf`.

- Workflow: `.github/workflows/projects-v2.yml`
- Protected policy: `.github/project-v2-policy.json`
- Request marker: `agent-project-v2:v1`
- Operation: `project.create_and_populate`
- Source: [Gateway Projects v2 implementation](https://github.com/mojtaba-arvin/github-agent-gateway/tree/031b5c726ae111369a7f9fbd03f9dc7f37600fbf)

The workflow is installed **disabled**. The protected policy has `enabled: false`; therefore issue/comment events cannot provision a project until the owner deliberately enables the feature after completing the credential and Environment setup below.

## Required owner setup before enabling

1. In GitHub Settings, create or inspect the `github-admin` Environment for this repository.
2. Configure required reviewers to include the repository owner, enable Prevent self-review, and restrict deployments to the protected `main` branch only.
3. Create a classic personal access token with only the `project` scope. GitHub currently does not support fine-grained PAT access to user-account-owned Projects. This board will contain Issues from this repository but will not be linked to the repository's Projects tab; therefore no repository Contents permission or `public_repo` scope is needed. Do not add `public_repo`, `repo`, `workflow`, `admin:org`, or unrelated scopes.
4. Add it as the Environment secret `GATEWAY_PROJECTS_TOKEN`. Never put it in Issues, repository files, workflow inputs, or ChatGPT.
5. Verify the Environment protection and secret configuration in GitHub Settings.
6. In a separate PR, change only `enabled: false` to `enabled: true` in `.github/project-v2-policy.json`.
7. Submit an `agent-project-v2:v1` request and inspect the preview. Approve only the corresponding protected apply run.

The capability must be treated as `INSTALLED_DISABLED` until these steps are complete. Installation does not prove that the Environment is protected, that the secret exists, or that a Project was created.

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

- Gateway source pin: `031b5c726ae111369a7f9fbd03f9dc7f37600fbf`
- Workflow SHA-256: `8dbb76d9c57caf92e69d8be905b8bff2c41e0251ed2ac84c65972fd279177398`
- Policy SHA-256: `685582f0fef21841220a289c9b2c4984215195128bfa94810e04f12b1e72909e`
- Runtime state: `INSTALLED_DISABLED_PENDING_ENVIRONMENT_AND_TOKEN`
