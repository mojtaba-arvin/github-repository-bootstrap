# Changelog

## [0.1.0-dev.21] - 2026-12-13

### Added
- Add the versioning and release engineering Skill, defining version decisions, compatibility checks, release records, and publication/verification destinations for each actual deliverable type.

All notable user-visible changes to GitHub Repository Bootstrap are recorded here. Entries describe impact and compatibility, not just implementation activity.

## [Unreleased]

### Changed
- Require GitHub Release display titles to match their version tags exactly, with a repository-owned payload validator and publication read-back check.

## [0.1.0-dev.20] - 2026-12-12

### Changed
- Make branch cleanup preserve useful information in durable records rather than retaining branch refs; archive only irreplaceable unique evidence.

## [0.1.0-dev.19] - 2026-12-12

### Fixed
- Register the immutable Gateway dev32 capability base so composite updates can safely recognize consumers on that exact Gateway ref.
- Preserve the required-operation-routing marker block during capability reconciliation and fail closed on malformed marker pairs.

### Changed
- Advance the embedded Gateway child pin to the verified dev39 source commit.
- Treat supported component combinations as explicit version pairs, retaining historical pairs only when their public contract tuple remains compatible.

### Documentation
- Define the source-snapshot versus release-commit distinction, the complete tag/Release procedure, and the stable-channel gate.
