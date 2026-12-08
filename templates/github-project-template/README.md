# Project Name

Describe what this project does, who it serves, and the problem it solves.

## Status

State the current maturity and known limitations. Do not claim production readiness without evidence.

## Quick start

Document the shortest supported installation and usage path. Keep prerequisites and commands reproducible.

## Engineering baseline

This repository includes a portable engineering baseline:

- [Engineering standard](.github/policies/engineering/v1/STANDARD.md)
- [Local engineering policy](.github/engineering-policy.json)
- [Bootstrap manifest](bootstrap-manifest.yaml)

For non-trivial work, Issues should state the problem, context, expected outcome, acceptance criteria, constraints, and validation method. Pull requests should explain the approach, changes, validation evidence, and material risks. Repository-specific governance may be stricter.

Dataset readiness is optional and advisory. It is not a product merge gate and does not grant commercial data-use rights.

## GitHub integration boundaries

This starter is designed to work in a Personal-owned repository or an Organization-owned repository. Organization membership is not a prerequisite for using the engineering baseline, Issues, pull requests, or the repository's own GitHub Actions.

The starter does not install a Gateway workflow, configure a GitHub App, create an Organization Project, or request Organization permissions. Add those integrations only when the project needs them and after reviewing their independent security and ownership boundaries.

If a project later uses the central GitHub Agent Gateway, distinguish its target-local task workflow from the central Issue Inbox. The public Gateway Issue Inbox accepts only verified public targets; private targets require a private, operator-owned Gateway fork and its own App. Never send private repository identifiers or operational details to a public Gateway Issue.

Organization Projects v2 is an optional central capability, not a requirement for this template. It requires the Project and target repository to belong to the same Organization and the Gateway App to have the Organization Projects permission.

## Documentation

- [Architecture decisions](docs/architecture.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)

## Development

Document prerequisites, development commands, tests, and formatting checks. Do not claim checks passed without evidence.

## License

This project is distributed under the license in [LICENSE](LICENSE). Confirm copyright ownership and license compatibility before publishing.
