# github-repository-bootstrap

A public repository for the implementation and documentation of GitHub repository bootstrap automation.

## Governance and policy

- [Branch naming policy](docs/branch-naming-policy.md)
- [Commit message policy](docs/commit-message-policy.md)
- [Repository governance and bootstrap state](docs/repository-governance.md)
- [Ecosystem architecture and trust boundaries](docs/ecosystem-architecture.md)
- [Portable Engineering Baseline v1](policies/engineering-baseline/v1/README.md)
- [Public project-template payload](templates/github-project-template/README.md)
- [Contributor guide](CONTRIBUTING.md)

The portable engineering baseline defines the public policy contract for non-trivial Issues and PRs, exact-head evidence, architecture decisions, provenance, and security/licensing boundaries. Dataset readiness is advisory and never a product merge gate.

The project-template payload under `templates/github-project-template/` is the public-safe starter source for new repositories. It includes the policy package, target-local configuration, policy-aware Issue/PR templates, and self-contained agent instructions. It contains no private Skills, orchestration, Organization credentials, or mandatory Gateway integration. The owner-side publisher consumes this payload from one immutable Bootstrap commit and verifies every generated file. The generated `github-project-template` repository has not yet been created; its visibility and license require explicit owner approval.

This implementation repository is not itself the generic project template. Use the reviewed payload (or its separately published template repository) for new projects; do not copy maintainer-only implementation state into every target repository.

## Repository operations

Use the connected GitHub integration directly for supported GitHub API operations when it already provides the required capability. The repository-local task-v1 workflow is a separate, optional execution path: fixed inspect/test/build scripts run inside the target repository's own GitHub Actions with `contents: read` and no secrets. It checks out an immutable public Gateway parser revision but does not submit target identifiers or task payloads to the public Gateway Issue Inbox. It works for Personal-owned and Organization-owned repositories when their own Actions are enabled and can read the public source.

The central Gateway Issue Inbox / App-backed control plane is a distinct, optional service. The public upstream Gateway accepts only verified public targets; private targets require an independently operated private Gateway fork with its own GitHub App and credentials. Never place private repository identifiers or operational data in an Issue on the public upstream. Organization Projects (GH-018) is another optional, central capability: it requires an Organization App grant and a target repository owned by the same Organization as the Project. Bootstrap does not install or provision Organization Projects and does not require an Organization.

Router and CircleCI are optional capacity paths, not prerequisites. GitHub Actions remains the default execution path; no standalone runtime or external hosted control plane is required.

Read [AGENTS.md](AGENTS.md) and [.github/agent-capabilities.md](.github/agent-capabilities.md). The repository's bootstrap manifest records immutable source pins, managed-path ownership, and verified GitHub state. This repository is owner-created rather than copied from the public project template; its own template provenance is therefore explicitly not applicable.
