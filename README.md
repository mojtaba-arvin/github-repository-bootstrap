# GitHub Repository Bootstrap

A reusable, Personal-first GitHub repository baseline and the canonical template for creating new repositories in this portfolio.

This repository is both the maintained bootstrap implementation and the GitHub template source. **Do not create or publish a second project-template repository.** Use GitHub's **Use this template** action on this repository when creating a new project.

## What a new repository receives

GitHub copies the files from this repository's default branch into a new repository with independent Git history. The copied baseline includes:

- Portable Engineering Baseline v1 and its validators.
- Agent guidance and the optional, read-only target-local task-v1 workflow.
- Root-level bug/feature Issue Forms, a PR template, a responsible security policy, and repository bootstrap scripts.
- Issue/PR governance checks, branch and commit-message validators.
- A schema-v2 manifest that separates desired, observed, applied, and migration state.
- Operator and architecture documentation.

After creation, replace project-specific README content, review the manifest, configure the trusted actor allowlist, and apply repository settings deliberately. The template is a starting point, not a claim that the new repository is already configured or verified.

## Create a repository from this template

1. Open this repository on GitHub and select **Use this template → Create a new repository**.
2. Choose the destination owner (your Personal account or an Organization) and repository visibility.
3. Create the repository. No Organization is required.
4. In the new repository, run bash scripts/github-repository-bootstrap/initialize-template.sh --apply. It discovers the destination repository and your authenticated numeric GitHub user ID, initializes the trusted actor allowlist, and clears copied source verification evidence. Review and commit the two changed files.
5. Enable GitHub Actions if it is not already enabled. Review the workflow permissions and required Actions allowlist.
6. Review bootstrap-manifest.json and run the documented audit before applying settings.
7. Apply the baseline ruleset only after the required PR gate has passed on the exact PR-head SHA. Use the owner-operated script in audit mode first; see [repository governance](docs/repository-governance.md).

## What GitHub template creation does not copy

GitHub template creation copies repository contents, not the source repository's operational state. A new repository does not inherit:

- Issues, pull requests, discussions, comments, milestones, Projects, releases, tags, or Git history.
- Branch protection, rulesets, repository Actions settings, environments, secrets, variables, webhooks, deploy keys, or installed GitHub Apps.
- Collaborators, teams, Organization membership, or other access grants.
- External service accounts, CI-provider connections, Gateway App registrations, or credentials.

Those are configured independently for each new repository. Never copy credentials or owner-specific identity values into a reusable template.

## Personal-first and optional integrations

- **Personal-first:** a Personal GitHub account and Personal-owned target repositories are fully supported. No Organization is required for the baseline or target-local task-v1 workflow.
- **Organization-optional:** the same repository baseline works in an Organization. Organization-only capabilities, such as GH-018 Organization Projects through a separately operated Gateway, are configured only when needed and when their ownership/permission requirements are met.
- **No ownership coupling:** the owner of this template, the owner of a Gateway instance, and the owner of a target repository are independent. Moving Gateway into an Organization does not require moving Personal-owned targets.
- **Gateway is optional:** use the connected GitHub integration directly for supported API operations. The target-local task-v1 workflow is a separate optional inspect/test/build execution path. The central Gateway Issue Inbox and App-backed operations are also optional and require their own operator configuration.

The public upstream Gateway accepts only verified public targets. Private targets require an independently operated private Gateway fork with its own App and installation. Never submit private repository identifiers or operational data to a public Gateway Issue.

## Manifest lifecycle

The manifest is versioned independently from the engineering policy. See [the v2 schema](bootstrap-manifest.schema.json), [the v1 migration schema](bootstrap-manifest-v1.schema.json), and [the observed snapshot schema](bootstrap-observed-state.schema.json). Validate the current manifest with `python3 scripts/github-repository-bootstrap/manifest_state.py validate` or `make manifest-validate`. Legacy schema-v1 manifests can be migrated with `python3 scripts/github-repository-bootstrap/manifest_state.py migrate --manifest bootstrap-manifest.json` to preview the v2 result; add `--write` only when the reviewed output should atomically replace the file. `observe --repository owner/name` reads the target through the authenticated GitHub CLI and pins every file read to one resolved commit SHA. Save its JSON output as a snapshot, then pass it to `audit` or `plan`; both are read-only and a plan never overwrites drifted or repository-owned paths. To materialize files in a local target directory, run `python3 scripts/github-repository-bootstrap/manifest_state.py apply --target-root <directory>` for a dry run, then add `--write` to create only missing bootstrap-managed files. The apply command verifies source digests, performs a complete preflight, refuses drift and unsafe paths, and verifies each write by read-back; it never overwrites existing files or changes GitHub.

## Development and validation

Python 3.12+; the test suite uses the standard library only.

    python3 -m unittest discover -s tests -v

See AGENTS.md, CONTRIBUTING.md, docs/repository-governance.md, and docs/ecosystem-architecture.md.

## Current source repository status

This source repository's own ruleset and CI evidence are recorded in bootstrap-manifest.json. GitHub's repository-template metadata is a separate repository setting; the source content is prepared for template use, but the metadata flag must be enabled once in the repository's GitHub settings. That setting does not affect the contents or use of the template.
