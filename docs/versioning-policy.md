# Component versioning and compatibility policy

**Policy version:** 1.0.0  
**Latest published Bootstrap release:** 0.1.0-dev.21 (immutable development pre-release; tag target `85eb7a199685b22a2b69f45be67a3c1015b41fe3`; component source snapshot `7ab9e3e82d63fa514a55a3aed82647f6de82f778`; GitHub Release ID `480048475`).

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

Stable Git tags use `vMAJOR.MINOR.PATCH`. Development and other pre-release tags use the same leading `v` and the explicit suffix, e.g. `v0.1.0-dev.21`. A tag must resolve to the exact release commit recorded in release metadata. A release must never be published from a moving branch name.

### GitHub Release display identity

For every newly published GitHub Release, `name` (the displayed Release title) **MUST equal `tag_name` byte-for-byte**. Do not prepend or append the product/repository name, channel labels, or other decoration. Examples:

| Tag | GitHub Release title |
|---|---|
| `v0.1.0-dev.21` | `v0.1.0-dev.21` |
| `v0.1.0-rc.1` | `v0.1.0-rc.1` |
| `v0.1.0` | `v0.1.0` |

Put human-readable product context, change summaries, and channel explanation in the release notes, not in the title. Validate the complete Release payload before publication and read back `name == tag_name` after publication. A mismatch is a publication failure. Published immutable Releases and tags must never be rewritten to repair historical naming; preserve their audit trail and enforce this rule on all new releases.

## Immutable releases and installation inputs

- Published version tags and release assets are immutable. Never force-update, move, or reuse a published version tag.
- Protect release tags with a GitHub tag ruleset that blocks updates and deletion for maintainers and automation.
- A release correction creates a new PATCH version; it does not rewrite the old tag.
- Install and upgrade plans must contain a full 40-character commit SHA for every component. A branch name, `main`, abbreviated SHA, or unverified tag is not an install pin.
- Resolve a release tag to its commit SHA and verify that it equals the expected release metadata before applying changes.
- Verify artifact SHA-256 digests before use. Verify GitHub provenance/attestations where the component publishes an artifact and the platform supports them.
- Pre-release pins require explicit development/preview intent. Stable installations reject pre-release versions unless the caller opts into the preview channel.

## Source snapshot, reviewed PR head, and release commit

A component source SHA and a release tag target are different, intentional references:

- The source snapshot SHA identifies the exact component content. It is recorded in the component compatibility matrix and the manifest's desired component state.
- The reviewed release PR head contains the source snapshot and the release metadata binding.
- The release commit SHA is the final commit after merge, and the release tag points to it.
- The source snapshot must be an ancestor of the reviewed PR head. With the repository's squash merge strategy, the final release commit may have different parent history; its tree SHA must exactly equal the reviewed PR head's tree SHA. Never attempt to embed a commit's own SHA inside that same commit.

Bootstrap v0.1.0-dev.19 demonstrates the squash case: source snapshot a2d59f3cfa687eb3da24f9ae28bccb322c350db2 is an ancestor of reviewed PR head 3cc3eb94f99035b4282225a28e3caa473502e77c. The immutable tag v0.1.0-dev.19 resolves to release commit 5a970416f0ad503f5f91aca231ab87ec5e30e6cb; both the reviewed PR head and release commit have tree SHA d3731243333816489357d750153406a43bbcab69. The squash merge intentionally does not preserve the source snapshot as an ancestor of the release commit. See the [release lifecycle](release-lifecycle.md) for the full verification procedure.

Bootstrap v0.1.0-dev.20 demonstrates the subsequent squash case: source snapshot 84cf1e419d6e34411a0ed8896745b6cd78534dec is an ancestor of reviewed PR head 93c44242d4cc64898a4ee4d17ee638b623df60af. The immutable tag v0.1.0-dev.20 resolves to release commit 5823737a69b219fdfa87b52071c522dbf3940d95; both the reviewed PR head and release commit have tree SHA caafcb87fc0f8cb1bbaaa9f259ed591af1811c99.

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

The current development baseline is pinned to exact source commits in `component-compatibility.json` (`github-repository-bootstrap` 0.1.0-dev.21 with Gateway 0.1.0-dev.39). The historical 0.1.0-dev.18 + 0.1.0-dev.31 and 0.1.0-dev.19 + 0.1.0-dev.39 pairs remain explicitly supported. Both current components are development pre-releases, not stable releases. Bootstrap dev21 must not be presented as a stable-channel release while its Gateway dependency remains on a development pre-release. The matrix deliberately includes an incompatible protocol-v2 example to prove that a mismatched client/server contract is rejected.


See also the [operational release lifecycle](release-lifecycle.md).
