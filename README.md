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

The project-template payload under `templates/github-project-template/` is the public-safe starter source for new repositories. It includes the policy package, target-local configuration, policy-aware Issue/PR templates, and self-contained agent instructions. It contains no private Skills or orchestration. The owner-side publisher is configured to consume this payload from one immutable Bootstrap commit and verify every generated file. The generated `github-project-template` repository has not yet been created; its visibility and license require explicit owner approval.

## Repository operations

This repository uses issue-linked branches, Conventional Commit messages, a PR-time policy gate, and the standard read-only GitHub Agent Gateway. Repository-level protection settings are applied separately by the authenticated owner bootstrap script and are not considered active until read-back verification succeeds.

Read [AGENTS.md](AGENTS.md) and [.github/agent-capabilities.md](.github/agent-capabilities.md). Shell/build/test execution must use this repository's own Gateway workflow when Actions are enabled; supported GitHub API operations use the connected GitHub integration directly.

The repository's bootstrap manifest records immutable source pins, managed-path ownership, and verified GitHub state. This repository is owner-created rather than copied from the public project template; its own template provenance is therefore explicitly not applicable.

## GitHub Projects v2

The repository includes an opt-in, protected Gateway workflow for creating a user-owned GitHub Projects v2 board populated with repository Issues (not linked to the repository's Projects tab). It is installed but disabled until the owner configures the protected `github-admin` Environment and the dedicated `GATEWAY_PROJECTS_TOKEN` secret. See [Projects v2 installation](docs/projects-v2-installation.md). The installed workflow and policy are pinned to Gateway commit `bdea40d7996a4f5482228d0d40d0d572965ac161`.
