# GitHub Repository Bootstrap

A reusable, Personal-first GitHub repository baseline and the canonical template for creating new repositories.

This repository is the maintained bootstrap implementation **and** the GitHub template source. Use this repository directly; do not create or maintain a second project-template repository.

## Create a new repository

1. Open [this repository](https://github.com/mojtaba-arvin/github-repository-bootstrap) and choose **Use this template → Create a new repository**.
2. Select the destination owner (your Personal account or an Organization), repository name, and visibility. A Personal account is fully supported; **no Organization is required**.
3. Create the repository. GitHub copies the default-branch files into a new repository with a fresh, unrelated Git history.
4. Clone the new repository and enter its root directory:
   ```bash
   gh repo clone OWNER/NEW-REPOSITORY
   cd NEW-REPOSITORY
   ```
5. Initialize destination-specific identity and authorization data:
   ```bash
   bash scripts/github-repository-bootstrap/initialize-template.sh
   bash scripts/github-repository-bootstrap/initialize-template.sh --apply
   ```
   The first command is a read-only preview. The second writes the authenticated operator's numeric GitHub user ID into the task-v1 trusted-actor allowlist, updates repository identity/provenance, and clears copied source-repository verification evidence. Review and commit the changes to `.github/agent-policy.json` and `bootstrap-manifest.json`.
6. Replace the project-specific sections of `README.md`, review `AGENTS.md`, the issue/PR templates, and the engineering policy. Keep only the workflows and checks that match the new project's actual build/test conventions.
7. Enable/review GitHub Actions, allowed actions, and workflow token permissions. The copied files do not configure repository settings.
8. Run the bootstrap settings tool in audit mode:
   ```bash
   bash scripts/github-repository-bootstrap/bootstrap.sh OWNER/NEW-REPOSITORY
   ```
   Review the proposed changes. Apply settings only after the required PR gate has passed on the exact current PR-head SHA. Follow [repository governance](docs/repository-governance.md).
9. Verify the destination's own CI, ruleset, branch protection, and task-v1 behavior before describing the new repository as operational.

Requirements for the local initializer: an authenticated GitHub CLI session (`gh auth login`), Git, and Python 3. The initializer uses only the standard library; it does not install packages. Run it from the root of the newly created repository.

### Trusted actor security boundary

The local initializer enrolls only the authenticated human GitHub `User` when the destination is not a fork and GitHub reports `ADMIN` as that account's `viewerPermission` on the exact repository. The no-secret Actions path is stricter: it accepts only the Personal repository owner, because `GITHUB_TOKEN` does not expose an Administration permission scope with which to verify arbitrary admin collaborators. Organization-owned destinations can use the local initializer as a verified repository admin. The Actions runtime identity is never used as the human actor.

The numeric IDs in `.github/agent-policy.json` authorize **Task-v1 execution only**. They do not restrict ordinary repository reading, agent-assisted development through normal PRs, GitHub collaboration, or PR merging; those remain governed by GitHub permissions, rulesets, and branch protection. Add or remove additional actors through a reviewed PR that updates the policy and manifest allowlists together. The PR changing the allowlist must be authored by an account GitHub identifies with the `OWNER` author association. Other collaborators may propose a change, but cannot author the allowlist PR. GitHub permissions and active rulesets continue to govern who may merge it. Keep the IDs unique and numeric; do not use usernames or bot identities.

## What the template provides

- Portable Engineering Baseline v1 and its validators.
- Agent guidance and an optional, read-only target-local task-v1 workflow.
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
- **Organization account:** the same baseline can also be used in an Organization, subject to that Organization's repository-creation and Actions policies.
- **No Organization dependency:** Bootstrap neither requires an Organization nor uses Organization Projects. Organization Projects v2 (GH-018) is a separate, optional capability of a separately operated Gateway control plane. It is not installed, configured, or invoked by this template.
- **Gateway separation:** the target-local task-v1 workflow is an optional execution path running in the target repository's own Actions. The central Gateway Issue Inbox and App-backed operations are separate optional services and require their own operator configuration.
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
