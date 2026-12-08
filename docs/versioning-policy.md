# Component versioning and compatibility policy

**Policy version:** 1.0.0  
**Current Bootstrap source version:** 0.1.0-dev.1 (development pre-release)

## Independent release streams

The following components have independent SemVer streams. Their version numbers do not imply synchronized releases:

- `commands`: private agent Skills and orchestration contracts. It is an instruction source, not a target-repository runtime dependency.
- `github-repository-bootstrap`: public lifecycle manager, installer, manifest and migration contracts.
- `github-agent-gateway`: public Gateway protocol, task workflow and execution/security contracts.

Each component publishes its own `VERSION` marker and release tags. The compatibility matrix, not matching version numbers, defines which combinations are supported.

## Semantic Versioning

Use SemVer 2.0.0:

- **MAJOR:** incompatible public contract or behavior change; requires migration guidance.
- **MINOR:** backward-compatible capability or contract addition.
- **PATCH:** backward-compatible defect or documentation correction.
- **Pre-release:** `-dev.N`, `-alpha.N`, `-beta.N`, or `-rc.N`; not a stable release and not eligible for stable-channel installation.

Stable Git tags use `vMAJOR.MINOR.PATCH`. A tag must resolve to the exact release commit recorded in release metadata. A release must never be published from a moving branch name.

## Immutable releases and installation inputs

- Published version tags and release assets are immutable. Never force-update, move, or reuse a published version tag.
- Protect release tags with a GitHub tag ruleset that blocks updates and deletion for maintainers and automation.
- A release correction creates a new PATCH version; it does not rewrite the old tag.
- Install and upgrade plans must contain a full 40-character commit SHA for every component. A branch name, `main`, abbreviated SHA, or unverified tag is not an install pin.
- Resolve a release tag to its commit SHA and verify that it equals the expected release metadata before applying changes.
- Verify artifact SHA-256 digests before use. Verify GitHub provenance/attestations where the component publishes an artifact and the platform supports them.
- Pre-release pins require explicit development/preview intent. Stable installations reject pre-release versions unless the caller opts into the preview channel.

## Compatibility and deprecation

- The machine-readable `component-compatibility.json` is authoritative for supported component, manifest-schema, request-protocol, and task-contract combinations.
- Unsupported or unknown combinations fail closed. Never silently upgrade a component or reinterpret a schema.
- A breaking contract requires a MAJOR version and a documented migration path.
- Deprecation notices must provide at least 90 calendar days before removal, except for an urgent security issue where the security advisory explains the shorter window and mitigation.
- A component must publish its minimum supported peer-contract versions and maximum versions where forward compatibility is not proven.
- Keep the current major and the immediately previous major compatible during the deprecation window when technically safe. Security fixes may be backported independently.

## Manifest requirements

A target manifest records each installed component's repository, release version, immutable source commit, relevant contract/schema version, and artifact digest where applicable. A manifest never stores credentials. The observed installed state and candidate desired state remain distinct; updating a matrix does not claim that any target repository has been upgraded.

## Development baseline

The current development combination is pinned to exact source commits in `component-compatibility.json`. Its `0.1.0-dev.1` markers are pre-release identifiers only; they are not published stable tags. The matrix deliberately includes an incompatible protocol-v2 example to prove that a mismatched client/server contract is rejected.
