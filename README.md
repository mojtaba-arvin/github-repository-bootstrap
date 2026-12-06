# github-repository-bootstrap

A repository for the implementation and documentation of GitHub repository bootstrap automation.

## Governance

- [Branch naming policy](docs/branch-naming-policy.md)
- [Commit message policy](docs/commit-message-policy.md)
- [Repository governance and bootstrap state](docs/repository-governance.md)
- [Contributor guide](CONTRIBUTING.md)

The repository uses issue-linked human branches, Conventional Commit messages, a PR-time policy gate, and the standard read-only GitHub Agent Gateway. Repository-level protection settings are applied separately by the authenticated owner bootstrap script and are not considered active until read-back verification succeeds.

## Agent execution

Read [AGENTS.md](AGENTS.md) and [.github/agent-capabilities.md](.github/agent-capabilities.md). Shell/build/test execution must use this repository's own Gateway workflow when Actions are enabled; supported GitHub API operations use the connected GitHub integration directly.
