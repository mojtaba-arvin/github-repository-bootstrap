# github-repository-bootstrap

A repository for the implementation and documentation of GitHub repository bootstrap automation.

## Governance

- [Branch naming policy](docs/branch-naming-policy.md)
- [Commit message policy](docs/commit-message-policy.md)
- [Repository governance and bootstrap state](docs/repository-governance.md)
- [Ecosystem architecture and trust boundaries](docs/ecosystem-architecture.md)
- [Contributor guide](CONTRIBUTING.md)

The repository uses issue-linked human branches, Conventional Commit messages, a PR-time policy gate, and the standard read-only GitHub Agent Gateway. Repository-level protection settings are applied separately by the authenticated owner bootstrap script and are not considered active until read-back verification succeeds.

## Agent execution

Read [AGENTS.md](AGENTS.md) and [.github/agent-capabilities.md](.github/agent-capabilities.md). Shell/build/test execution must use this repository's own Gateway workflow when Actions are enabled; supported GitHub API operations use the connected GitHub integration directly.

The repository's bootstrap manifest records immutable source pins, managed-path ownership, and verified GitHub state. The repository is owner-created rather than copied from the public project template; the template source is therefore explicitly marked not applicable.


## GitHub Projects v2

The repository includes an opt-in, protected Gateway workflow for creating a GitHub Projects v2 planning board from repository Issues. It is installed but disabled until the owner configures the protected `github-admin` Environment and the dedicated `GATEWAY_PROJECTS_TOKEN` secret. See [Projects v2 installation](docs/projects-v2-installation.md). The installed workflow and policy are pinned to Gateway commit `84920bb83e9c02893266dba8b65f66607291645d`.
