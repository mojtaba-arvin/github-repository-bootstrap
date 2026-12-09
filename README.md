# GitHub Repository Bootstrap

A reusable, Personal-first GitHub repository baseline and the canonical template for creating new repositories.

This repository is the maintained bootstrap implementation **and** the GitHub template source. Use this repository directly; do not create or maintain a second project-template repository.

## Create a new repository

1. Open [this repository](https://github.com/mojtaba-arvin/github-repository-bootstrap) and choose **Use this template → Create a new repository**.
2. Select the destination owner (your Personal account or an Organization), repository name, and visibility. A Personal account is fully supported; **no Organization is required**.
3. Create the repository. GitHub copies the default-branch files into a new repository with a fresh, unrelated Git history.
4. Open the destination repository's **Actions** tab and run **Initialize template repository** from its default branch. The workflow validates the initiating human and destination, previews the changes, then creates a dedicated issue-linked branch and pull request. It never pushes to the default branch. Set `preview_only=true` to validate and preview without creating an Issue, branch, or PR.
5. Review and merge the initialization PR. It updates `.github/agent-policy.json` and `bootstrap-manifest.json` with destination identity/provenance, enrolls the verified Personal repository owner as the initial Task-v1 actor, and clears copied source-repository verification evidence. No local clone, local GitHub CLI login, Gateway installation, or workstation package installation is required for this path.
6. Replace the project-specific sections of `README.md`, review `AGENTS.md`, the issue/PR templates, and the engineering policy. Keep only the workflows and checks that match the new project's actual build/test conventions.
7. Enable/review GitHub Actions, allowed actions, and workflow token permissions. If the workflow cannot create its Issue or PR, enable **Allow GitHub Actions to create and approve pull requests** in Settings → Actions → General and verify that the repository/Organization permits the requested token permissions. GitHub template creation does not copy these settings.
8. Run the bootstrap settings tool in audit mode when you are ready:
   ```bash
   bash scripts/github-repository-bootstrap/bootstrap.sh OWNER/NEW-REPOSITORY
   ```
   Review the proposed changes. Apply settings only after the required PR gate has passed on the exact current PR-head SHA. Follow [repository governance](docs/repository-governance.md).
9. Verify the destination's own CI, ruleset, branch protection, and task-v1 behavior before describing the new repository as operational.

### Alternative local initialization

For an Organization-owned destination, the no-secret Actions workflow intentionally fails closed because the standard workflow token cannot prove that an arbitrary Organization collaborator is an admin. A human repository admin can instead use the local initializer from a clone:

```bash
gh repo clone OWNER/NEW-REPOSITORY
cd NEW-REPOSITORY
bash scripts/github-repository-bootstrap/initialize-template.sh
bash scripts/github-repository-bootstrap/initialize-template.sh --apply
```

This path requires an authenticated GitHub CLI session (`gh auth login`), Git, and Python 3. It uses only the standard library and verifies that the authenticated human is a `User`, the destination is not a fork, and GitHub reports `ADMIN` as the account's `viewerPermission`. No third-party Python packages are installed.

The local initializer enrolls the authenticated actor only when the repository owner is a Personal `User` and the actor's numeric ID matches that owner ID. For an Organization-owned repository, or a Personal repository where the admin is not the owner, it initializes destination metadata and provenance but preserves the existing actor allowlist. If that list is empty, Task-v1 remains disabled. This is intentional: the standard Actions token and PR author association do not independently prove Organization-admin membership. An Organization-specific admin attestation capability is not currently implemented.

### Trusted actor security boundary

The no-secret Actions path accepts only the Personal repository owner after matching the event sender ID/login to the workflow actor context, verifying the non-fork destination, and requiring dispatch from the default branch. The workflow never enrolls the Actions bot as the human actor. Its bot-authored PR includes a run attestation; the trusted-actor validator verifies that the exact successful workflow-dispatch run was initiated by the repository owner and matches the PR's base branch and SHA.

The numeric IDs in `.github/agent-policy.json` authorize **Task-v1 execution only**. They do not restrict ordinary repository reading, agent-assisted development through normal PRs, GitHub collaboration, or PR merging; those remain governed by GitHub permissions, rulesets, and branch protection. Add or remove additional actors through a reviewed PR that updates the policy and manifest allowlists together. The PR changing the allowlist must be authored by an account GitHub identifies with the `OWNER` author association, or be the attested bot PR from the owner-dispatched initialization workflow. Other collaborators may propose a change, but cannot author the allowlist PR. Keep each trusted actor as a unique numeric GitHub user ID; do not use usernames or bot identities.

## What the template provides

- Portable Engineering Baseline v1 and its validators.
- Agent guidance and an optional, read-only target-local task-v1 workflow.
- Destination-owned, manually dispatched initialization workflow with preview mode and issue-linked PR creation.
- Root-level bug/feature Issue Forms, a PR template, and a security reporting policy.
- Issue/PR governance checks, branch and commit-message validators.
- A schema-v2 manifest separating desired, observed, applied, and migration state.
- Bootstrap scripts, tests, and operator/architecture documentation.

The template is a starting point, not a claim that a newly generated repository is already configured, tested, or verified. The new repository owner must tailor project-specific content and independently verify its settings and CI.

## What GitHub does not copy

GitHub template creation copies repository contents, not source-repository operational state. A new repository does not inherit:

- Issues, pull requests, discussions, comments, milestones, Projects, releases, tags, or Git history.
- Branch protection, rulesets, Actions settings, environments, secrets, variables, webhooks, deploy keys, installed GitHub Apps, or external CI connections.
- Collaborators, teams, Organization membership, or other access grants.
- Gateway App registrations, installations, private keys, or credentials.

Configure these independently in each destination. Never place credentials or owner-specific identity values in the reusable template. GitHub's template behavior and fresh-history model are documented in [Creating a repository from a template](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template).

## Personal-first; Organization capabilities are optional

- **Personal account:** the baseline, repository governance, bootstrap scripts, and target-local task-v1 workflow are designed to work in a Personal-owned repository.
- **Organization account:** the same baseline can also be used in an Organization, subject to that Organization's repository-creation and Actions policies. Use the local admin initializer when the Organization-owned repository cannot prove the initiating admin through the standard Actions token.
- **No Organization dependency:** Bootstrap neither requires an Organization nor uses Organization Projects. Organization Projects v2 (GH-018) is a separate, optional capability of a separately operated Gateway control plane. It is not installed, configured, or invoked by this template.
- **Gateway separation:** the destination-owned initialization workflow and target-local task-v1 workflow run in the target repository's own Actions. Neither requires nor dispatches through the central Gateway. The central Gateway Issue Inbox and App-backed operations are separate optional services and require their own operator configuration.
- **No ownership coupling:** the template owner, Gateway instance owner, and destination repository owner are independent.

For public-upstream Gateway operations, only verified public targets are eligible. Private targets must not send identifiers or operational data to the public upstream Issue Inbox; use an appropriately private, operator-controlled Gateway instance if central Gateway operations are needed.

## Manifest lifecycle

The manifest is versioned independently from the engineering policy. See [the v2 schema](bootstrap-manifest.schema.json), [the v1 migration schema](bootstrap-manifest-v1.schema.json), and [the observed snapshot schema](bootstrap-observed-state.schema.json).

Validate the current manifest with `python3 scripts/github-repository-bootstrap/manifest_state.py validate` or `make manifest-validate`. Legacy schema-v1 manifests can be migrated with `python3 scripts/github-repository-bootstrap/manifest_state.py migrate --manifest bootstrap-manifest.json` to preview the v2 result; add `--write` only after reviewing the output. `observe --repository OWNER/REPOSITORY` reads managed paths through the authenticated GitHub CLI at one resolved commit SHA. Save its JSON output and pass it to `audit` or `plan`; both are read-only. The local `apply --target-root DIRECTORY` command is a dry run; add `--write` to create only missing bootstrap-managed files after digest and safety checks. It never overwrites existing files or changes GitHub settings.

## Development and validation

Python 3.12+; the test suite uses the standard library only.

```bash
python3 -m unittest discover -s tests -v
```

See [AGENTS.md](AGENTS.md), [CONTRIBUTING.md](CONTRIBUTING.md), [repository governance](docs/repository-governance.md), and [ecosystem architecture](docs/ecosystem-architecture.md).

## Template source status

**Template enabled.** The GitHub repository-template setting is enabled on this source repository (`is_template=true`). Use **Use this template** to create a new project. This setting is GitHub repository metadata; it is not an Organization capability and does not change the files copied to destinations.
