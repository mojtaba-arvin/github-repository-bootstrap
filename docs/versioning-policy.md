# Component versioning and compatibility policy

**Policy version:** 1.0.0  
**Current Bootstrap source version:** 0.1.0-dev.19 (development pre-release candidate; publication pending)

## Independent release streams

Bootstrap and Gateway have independent SemVer streams. Their version numbers do not imply synchronized releases:

- `github-repository-bootstrap`: public lifecycle manager, installer, manifest and migration contracts.
- `github-agent-gateway`: public Gateway protocol, task workflow and execution/security contracts.

Each public component publishes its own `VERSION` marker and release tags. The compatibility matrix, not matching version numbers, defines which combinations are supported.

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

## Source snapshot and release commit

A component source SHA and a release tag target are different, intentional references:

- The source snapshot SHA identifies the exact component content. It is recorded in the component compatibility matrix and the manifest's desired component state.
- The release commit SHA is the final reviewed commit containing release metadata, including the version, changelog, manifest, and compatibility-matrix binding. The release tag points to this commit.
- The source snapshot must be an ancestor of the release commit. Never attempt to embed a commit's own SHA inside that same commit.

For example, Bootstrap v0.1.0-dev.18 records source snapshot 93b357f8cd25280e12fb14d0779297814857cb2d, while the immutable v0.1.0-dev.18 tag resolves to release commit 70fe8321b15999ddafae07677ed96e60736e9b53. This is not a mismatch. See the [release lifecycle](release-lifecycle.md) for the complete two-commit binding procedure.

## Compatibility and deprecation

- The machine-readable `component-compatibility.json` is authoritative for supported component, manifest-schema, request-protocol, and task-contract combinations.
- Unsupported or unknown combinations fail closed. Never silently upgrade a component or reinterpret a schema.
- A breaking contract requires a MAJOR version and a documented migration path.
- Deprecation notices must provide at least 90 calendar days before removal, except for an urgent security issue where the security advisory explains the shorter window and mitigation.
- A component must publish its minimum supported peer-contract versions and maximum versions where forward compatibility is not proven.
- Keep the current major and the immediately previous major compatible during the deprecation window when technically safe. Security fixes may be backported independently.

## Supported combination semantics

The top-level components in component-compatibility.json record the current component baselines and immutable source pins. The supported_combinations array is an explicit allowlist of exact version pairs and their public contract tuple. Historical pairs may remain supported when their manifest, Gateway protocol, and task contracts remain compatible; they are not rejected merely because they are below the latest development baseline. Unknown pairs are not implicitly supported. The manifest's desired component pins must still meet the current baseline policy.

## Manifest requirements

A target manifest records each installed component's repository, release version, immutable source commit, relevant contract/schema version, and artifact digest where applicable. A manifest never stores credentials. The observed installed state and candidate desired state remain distinct; updating a matrix does not claim that any target repository has been upgraded.

## Development baseline

The current development baseline is pinned to exact source commits in `component-compatibility.json` (`github-repository-bootstrap` 0.1.0-dev.19 with Gateway 0.1.0-dev.39). The historical 0.1.0-dev.18 + 0.1.0-dev.31 pair remains explicitly supported. Both are development pre-releases, not stable releases. Bootstrap dev19 must not be presented as a stable-channel release while its Gateway dependency remains on a development pre-release. The matrix deliberately includes an incompatible protocol-v2 example to prove that a mismatched client/server contract is rejected.


See also the [operational release lifecycle](release-lifecycle.md).
