# GitHub Repository Bootstrap

A reusable, Personal-first GitHub repository baseline and the canonical template for creating new repositories.

This repository is the maintained bootstrap implementation **and** the GitHub template source. Use this repository directly; do not create or maintain a second project-template repository.

## Create a new repository

1. Open [this repository](https://github.com/mojtaba-arvin/github-repository-bootstrap) and choose **Use this template → Create a new repository**.
2. Select the destination owner (your Personal account or an Organization), repository name, and visibility. A Personal account is fully supported; **no Organization is required**.
3. Create the repository. GitHub copies the default-branch files into a new repository with a fresh, unrelated Git history.
4. Have the configured central Gateway initialize the destination. The agent submits a Gateway request; Gateway verifies the human requester's effective `admin` permission, then dispatches the destination-owned **Initialize template repository** workflow at the exact current default-branch SHA. No local clone, local `gh auth`, or manual Actions dispatch is required. Set `preview_only=true` in the Gateway dispatch for a read-only preview.
5. Review and merge the initialization PR. It updates `.github/agent-policy.json` and `bootstrap-manifest.json` with destination identity/provenance, enrolls the Gateway-verified repository administrator as the initial Task-v1 actor, and clears copied source-repository verification evidence. No local clone, workstation package installation, or direct workflow dispatch is required.
6. Replace the project-specific sections of `README.md`, review `AGENTS.md`, the issue/PR templates, and the engineering policy. Keep only the workflows and checks that match the new project's actual build/test conventions.
7. Ensure GitHub Actions is enabled and the configured Gateway App installation includes the destination repository. If the App installation uses selected repositories, the new destination must be included; an all-repositories installation avoids repeating this per repository. If the target workflow cannot create its Issue or PR, enable **Allow GitHub Actions to create and approve pull requests** in Settings → Actions → General and verify repository/Organization token policies. GitHub template creation does not copy these settings or App installations.
8. Optional settings audit: the local bootstrap settings script is an emergency/developer tool, not part of automatic template initialization. Do not run it as a prerequisite. If you intentionally choose the local audit path, it requires a clone and an authenticated GitHub CLI session; review all proposed changes and never bypass the exact-head PR gate. Follow [repository governance](docs/repository-governance.md).
9. Verify the destination's own CI, ruleset, branch protection, and task-v1 behavior before describing the new repository as operational.

### Emergency local fallback

The local initializer is an emergency/developer fallback only. It is not the normal onboarding path and does not provide the Gateway's central identity attestation. Prefer the Gateway flow above for Personal and Organization-owned destinations. The fallback requires a clone and an authenticated GitHub CLI session:

```bash
gh repo clone OWNER/NEW-REPOSITORY
cd NEW-REPOSITORY
bash scripts/github-repository-bootstrap/initialize-template.sh
bash scripts/github-repository-bootstrap/initialize-template.sh --apply
```

This path requires an authenticated GitHub CLI session (`gh auth login`), Git, and Python 3. It uses only the standard library and verifies that the authenticated human is a `User`, the destination is not a fork, and GitHub reports `ADMIN` as the account's `viewerPermission`. No third-party Python packages are installed.

The local fallback enrolls the authenticated actor only when the repository owner is a Personal `User` and the actor's numeric ID matches that owner ID. For an Organization-owned repository, or a Personal repository where the admin is not the owner, it initializes destination metadata and provenance but preserves the existing actor allowlist. This limitation applies only to the local fallback. The standard Gateway path supports both Personal and Organization-owned destinations and verifies effective `admin` permission through GitHub's collaborator-permission endpoint using an App installation token with `Metadata: read`.

### Trusted actor security boundary

The Gateway initialization path uses two correlated Gateway Issues authored by the same currently trusted human: a fresh permission lookup and a workflow-dispatch request. Gateway verifies the actor's effective repository permission is `admin`; it injects the dispatch Issue number, actor ID, and actor login into the target workflow from the re-fetched Issue context, never from caller-supplied values. The destination verifies both Issues, the 15-minute permission freshness window, both successful Gateway Apply runs, the exact dispatch run/SHA, the Gateway App slug, and the actual workflow dispatcher identity. It never trusts a caller-supplied actor ID by itself and never enrolls the Gateway bot as the human actor.

The numeric IDs in `.github/agent-policy.json` authorize **Task-v1 execution only**. They do not restrict ordinary repository reading, agent-assisted development through normal PRs, GitHub collaboration, or PR merging; those remain governed by GitHub permissions, rulesets, and branch protection. Add or remove additional actors through a reviewed PR that updates the policy and manifest allowlists together. The PR changing the allowlist must be authored by an account GitHub identifies with the `OWNER` author association, or be the attested bot PR from a successful Gateway-dispatched initialization workflow. Other collaborators may propose a change, but cannot author the allowlist PR. Keep each trusted actor as a unique numeric GitHub user ID; do not use usernames or bot identities.

## What the template provides

- Portable Engineering Baseline v1 and its validators.
- Agent guidance and an optional, read-only target-local task-v1 workflow.
- Destination-owned, Gateway-dispatched initialization workflow with independently verified human-admin attestation, preview mode, and issue-linked PR creation.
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
- **Organization account:** the same baseline works in an Organization. Gateway verifies the initiating human's effective `admin` role, including Organization/team-derived grants, before dispatching initialization. The destination must be eligible for the configured Gateway instance.
- **No Organization dependency:** Bootstrap neither requires an Organization nor uses Organization Projects. Organization Projects v2 (GH-018) is a separate, optional capability of a separately operated Gateway control plane. It is not installed, configured, or invoked by this template.
- **Gateway orchestration:** the central Gateway authenticates the requester, verifies effective admin permission, and dispatches the initialization workflow. The actual initializer still runs on the destination repository's own Actions Runner. Target-local task-v1 remains separate and read-only.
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
