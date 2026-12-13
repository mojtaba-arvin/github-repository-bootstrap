# Release lifecycle

This document defines the GitHub-native release process for GitHub Repository Bootstrap. It separates source readiness, release metadata, publication, and consumer acceptance.

## Component and artifact model

Bootstrap and Gateway have independent SemVer streams. Their version numbers are not synchronized and do not imply compatibility by themselves.

- VERSION is the component's single version marker.
- component-compatibility.json is the authoritative allowlist of supported Bootstrap/Gateway version pairs and their public contract tuple.
- bootstrap-manifest.json records desired and applied component state separately. Updating a compatibility matrix never claims that a consumer has already upgraded.
- A Bootstrap release is distributed as source through an immutable Git commit, tag, and GitHub Release. Bootstrap is a repository template and maintenance tool, not a PyPI package; no Python package publication is implied.
- Every install, update, and release binding uses a full immutable commit SHA. Branch names and moving refs are never accepted as release inputs.

## GitHub Release title identity

The GitHub Release `name` must equal its `tag_name` exactly. This is a machine-checkable identity rule, not a cosmetic preference. For example, tag `v0.1.0-dev.21` must have the title `v0.1.0-dev.21`; titles such as `Bootstrap-v0.1.0-dev.21`, `github-repository-bootstrap-v0.1.0-dev.21`, or `v0.1.0-dev.21 (development)` are invalid. Keep product context and human-readable summaries in the release notes.

Before GH-008 publication, validate the intended Release payload with `make release-metadata-validate RELEASE_JSON=/path/to/release.json`; the JSON must contain the exact `tag_name` and `name` fields. After publication, read back the Release and verify exact equality in addition to its tag, immutable flag, prerelease flag, notes, and target SHA. Do not report publication as verified if the title differs.

Existing published Releases in this repository are marked immutable by GitHub. Their historical display names cannot be normalized in place; do not delete/recreate Releases or move tags to cosmetically repair them. Retain the historical record and apply the exact-equality rule to every new publication.

## Source snapshot, reviewed PR head, and release commit

A release has three distinct commit identities:

1. The **source snapshot SHA** identifies the exact component content being released. It is recorded in component-compatibility.json and in the manifest's desired component state.
2. The **reviewed release PR head SHA** identifies the complete reviewed tree containing the source snapshot plus release metadata, including VERSION, CHANGELOG.md, bootstrap-manifest.json, and component-compatibility.json.
3. The **release commit SHA** is the final commit on the default branch after the PR is merged. The immutable version tag points to this commit.

The source snapshot must be an ancestor of the reviewed release PR head. No functional changes may be introduced after the source snapshot; subsequent commits on the release PR branch may bind release metadata only. If the source snapshot was merged to main before a separate release-metadata PR, it is also reachable from main. If implementation and release metadata are reviewed in one PR, the source snapshot may remain on that PR's history until merge.

This repository's configured merge strategy is squash. A squash merge creates a new commit with rewritten parent history, so the source snapshot is not necessarily an ancestor of the final release commit. For a squash merge, require the final release commit's tree SHA to equal the reviewed PR head's tree SHA. This proves that the tagged release contains exactly the reviewed tree without incorrectly requiring ancestry that squash merging does not preserve.

Bootstrap v0.1.0-dev.18 is an ancestry-preserving example: source snapshot 93b357f8cd25280e12fb14d0779297814857cb2d is recorded in the component metadata, while tag v0.1.0-dev.18 resolves to release commit 70fe8321b15999ddafae07677ed96e60736e9b53.

Bootstrap v0.1.0-dev.19 demonstrates the squash case:
- Source snapshot: a2d59f3cfa687eb3da24f9ae28bccb322c350db2.
- Reviewed release PR head: 3cc3eb94f99035b4282225a28e3caa473502e77c.
- Final release commit and immutable tag target: 5a970416f0ad503f5f91aca231ab87ec5e30e6cb.
- Reviewed PR-head tree and final release-commit tree: d3731243333816489357d750153406a43bbcab69.

The source snapshot is an ancestor of the reviewed PR head, and the final release commit has the identical tree. The source snapshot's absence from the squash-created release commit's ancestry is expected.

Bootstrap v0.1.0-dev.20 is a verified historical squash case:
- Source snapshot: 84cf1e419d6e34411a0ed8896745b6cd78534dec.
- Reviewed release PR head: 93c44242d4cc64898a4ee4d17ee638b623df60af.
- Final release commit and immutable tag target: 5823737a69b219fdfa87b52071c522dbf3940d95.
- Reviewed PR-head tree and final release-commit tree: caafcb87fc0f8cb1bbaaa9f259ed591af1811c99.

The source snapshot is an ancestor of the reviewed PR head, and the final release commit has the identical tree. The tag is an immutable development pre-release; its publication does not satisfy the stable-channel gate.

## Release stages

1. **Plan.** Create or reuse an issue with scope, affected contracts, acceptance criteria, release channel, and consumer impact. Determine whether the change is PATCH, MINOR, MAJOR, or pre-release work.
2. **Implement.** Make code, tests, and documentation changes on an issue-linked branch. Keep VERSION at the intended candidate version. Run the full test suite and all local validators.
3. **Freeze the source snapshot.** Identify the exact source commit that contains the complete candidate implementation. Verify it is an ancestor of the reviewed release PR head and that the exact source/PR checks pass. If the source was merged before a separate release-metadata PR, also verify it is reachable from main. For a single release PR, do not require the source snapshot to be on main before merge. Do not change functional files after this snapshot.
4. **Bind release metadata.** In a commit after the frozen source snapshot on the release PR branch (or in a separate release-metadata PR based on that snapshot), update the component source SHA in component-compatibility.json and bootstrap-manifest.json. Update the current component versions, exact supported combinations, policy version, and CHANGELOG.md. Keep historical supported combinations only when their contract tuple remains valid. Release metadata commits must not add functional changes.
5. **Review and merge.** Open or update the release PR. Require the exact PR-head policy tests, compatibility validator, package-integrity validator, workflow parsing, branch-name and commit-message checks, and trusted-actor policy. Merge only through the configured ruleset; no bypass, direct push to main, or weakened check. When squash is used, read back the final merge commit and require its tree SHA to equal the reviewed PR head's tree SHA.
6. **Create the protected tag.** Resolve the final merge/release commit SHA. Use the configured Gateway's GH-007 tag capability to create the exact vVERSION tag only after verifying the v* tag ruleset blocks updates and deletion. The current Gateway dev39 capability catalog marks protected-tag creation E2E as pending. Treat a tag operation as unverified for this target until the exact tag object and Release are read back; successful target-specific evidence does not itself change the central capability-catalog status. Never weaken the ruleset, add bypass actors, move a tag, or reuse an existing tag.
7. **Publish the GitHub Release.** Use Gateway GH-008 to create and publish the Release for that exact tag. Set the prerelease flag for a -dev.N, -alpha.N, -beta.N, or -rc.N version. Stable versions use a non-prerelease Release. Release notes must match the dated CHANGELOG.md section. Do not publish from a moving branch.
8. **Verify publication.** Read back the tag object and dereference it to the exact release commit. Verify the Release URL, `name == tag_name`, tag name, immutable flag, prerelease flag, notes, and target SHA. A successful tag or Release API response alone is not final evidence.
9. **Prove consumer acceptance.** Use GH-021 Template Update Preview before Apply. Preview must be read-only and bind the exact source commit, destination base SHA, changed path set, ownership map, per-path content SHA-256 and modes, and composite plan digest. Apply must reuse the exact Preview digest and idempotency key. For an existing PR, bind the exact PR number, tracking Issue, branch, and head SHA in both operations. Verify the resulting PR head and read back every changed path before relying on destination CI and merge governance.

## Compatibility rules

The components object in component-compatibility.json records the current component baselines and immutable source pins. supported_combinations is an explicit allowlist of exact version pairs and contract tuples; it can retain older releases when their public contracts remain compatible. The validator checks each listed pair's SemVer values and contract tuple. It does not infer support from matching version numbers or from a newer Gateway version alone.

The manifest's desired component pins must meet the current baseline policy. A target with an older Gateway lock is upgraded only when its exact immutable ref and capability base are registered and the child plan can safely reconcile its files. Unknown, ambiguous, malformed, or conflicting bases fail closed. Never bypass a capability-base failure by weakening hash checks or forcing a version downgrade.

## Stable-channel gate

A development release is a pre-release, regardless of how complete its implementation or tests are. A stable Bootstrap release requires:

- A stable Bootstrap version and immutable release tag.
- A stable Gateway dependency pin and an explicitly supported stable component pair.
- Full exact-head regression and compatibility checks.
- A successful live consumer Preview/Apply and read-back acceptance for the relevant update contract.
- An active tag ruleset that prevents release-tag mutation and deletion.
- Dated release notes and verified publication evidence.

While the selected Gateway dependency remains at 0.1.0-dev.39, Bootstrap 0.1.0-dev.21 remains a development pre-release. Do not publish v0.1.0 as stable on this dependency pair.

## Security and rollback

- Never include tokens, App credentials, private keys, or installation secrets in manifests, changelogs, release notes, or test evidence.
- Never force-update, move, or delete a published release tag. Correct a release by publishing a new version.
- Prefer reverting to a previously published immutable commit for rollback; do not rewrite history.
- A failed Preview creates no target writes. A failed Apply must be reconciled by reading the exact branch and PR state before any retry.
- A Gateway dispatch, a merged source PR, or a release tag alone does not prove consumer acceptance.
