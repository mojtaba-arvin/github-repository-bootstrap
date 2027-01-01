# Changelog

All notable user-visible changes to GitHub Repository Bootstrap are recorded here. Entries describe impact and compatibility, not just implementation activity.

## [Unreleased]

## [1.2.4] - 2027-01-01

### Fixed
- Support hash-bound consumer JavaScript branch validators in Template Update planning and the portable branch hook; statically parse one literal regex without executing destination code and fail closed on missing Node or unexpected validator exits.
- Normalize GitHub REST `sha` and GraphQL `oid` tree-entry digests when recognizing exact Bootstrap default branch-policy files, and keep modified or unrecognized policy inputs fail-closed.
- Recognize historical default branch-policy documentation only when the destination manifest's applied Bootstrap version and commit match an immutable published release and the document blob matches its preserved source snapshot.
- Register the exact immutable Gateway Child 0.3.7 capability snapshot for Template Update reconciliation with a digest-verified migration base.
- Accept valid noncanonical legacy destination `bootstrap-manifest.schema.json` formatting during `update-policy-v1` reconciliation while retaining canonical source validation, duplicate-key rejection, and fail-closed semantic conflict checks.

### Compatibility
- Add the exact Bootstrap 1.2.4 + Gateway 0.8.3 component pair for manifest schema 2, `gateway-request:v1`, and `task-v1`.

## [1.2.3] - 2026-12-28

### Fixed
- Register the exact immutable Gateway Child v0.8.3 capability snapshot for Bootstrap Template Update reconciliation, with regression coverage and byte-identical historical migration-base reuse.

### Compatibility
- Add the exact Bootstrap 1.2.3 + Gateway 0.8.3 component pair for manifest schema 2, gateway-request:v1, and task-v1. Gateway runtime source acceptance remains PENDING_GATEWAY until the exact v1.2.3 source pin is accepted.

