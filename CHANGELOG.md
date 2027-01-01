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

## [1.2.2] - 2026-12-28

### Added
- Reconcile the repository Actions setting that allows GitHub Actions to create and approve pull requests through Gateway during explicit Bootstrap administration apply; preserve default workflow permissions and verify the setting by read-back.

### Fixed
- Honor explicit manifest branch-deletion overrides in administration evidence and `bootstrap.sh --apply`, while retaining `true` as the legacy/default value.
- Align the Gateway child Skill locator, lock, manifest, and active compatibility pair with the pinned Gateway 0.8.3; preserve historical pairs and require fresh GH-022 qualification before marking the current installation verified.
- Validate existing schema-v2 manifests against the exact pinned Bootstrap source schema before planning managed schema updates, allowing forward contract changes while retaining exact destination-schema reconciliation and fail-closed conflict checks.

## [1.2.1] - 2026-12-28

### Fixed
- Restore the immutable schema-v2 migration base to its exact historical bytes so the declared SHA-256 remains valid and Gateway release-compatibility reconciliation can verify the v1.2.1 source.
- Add regression coverage requiring every manifest-declared reconciliation base to exist and match its declared SHA-256.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. Register the exact Bootstrap 1.2.1 + Gateway 0.4.0 component pair. The source descriptor remains PENDING_GATEWAY until exact Gateway runtime acceptance is independently verified.

## [1.2.0] - 2026-12-28

### Added
- Add destination branch-policy attestation v1 for custom policies, binding the selected validator, preferred Issue-branch template, and every present branch-policy support, enforcement, hook, Skill, and governance file by SHA-256 without executing destination code.
- Allow consumers to explicitly set `repository_administration.desired.delete_branch_on_merge=false` while preserving the Bootstrap default of `true`; consumers that opt out of automatic deletion use the guarded Gateway GH-005 lifecycle.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. Register the exact Bootstrap 1.2.0 + Gateway 0.4.0 component pair. The source descriptor remains `PENDING_GATEWAY` until exact Gateway runtime acceptance is independently verified.

## [1.1.5] - 2026-12-27

### Fixed
- Recognize the exact pinned Bootstrap default branch-policy loader, validator, enforcement workflow/hook, and informational policy files without executing destination code.
- Keep modified validators, custom dynamic policies, and local governance documents fail-closed while avoiding false `DESTINATION_BRANCH_POLICY_UNSUPPORTED` deferrals for unmodified Bootstrap consumers.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. Register the exact supported pair with Gateway 0.4.0.

## [1.1.4] - 2026-12-27

### Fixed
- Restore bounded Gateway Issue result polling during template initialization and verify both correlated Apply runs against the exact workflow path, event, run ID, terminal status, and successful conclusion.
- Verify the result-comment Gateway App identity against the exact GitHub Bot login and numeric actor ID before accepting initialization attestation.
- Honor each consumer's exact branch naming policy for Template Update branches; bind validator source digests and patterns into the plan and fail closed for unsupported policies.
- Preserve the 15-minute permission freshness window, exact actor/request/target/SHA binding, and fail-closed behavior.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. Register exact supported pairs with Gateway 0.3.3 and 0.4.0.

## [1.1.3] - 2026-12-26

### Fixed
- Reconcile the shared `update-policy-v1` schema extension by verifying identical policy definitions, deterministically unioning migration identifiers, and retaining fail-closed three-way conflict detection for unrelated edits.
- Reset copied self-adoption provenance during template initialization so destination manifests do not inherit stale source commit, release, or verification evidence.
- Pin the 1.1.3 functional source to the reviewed main-branch commit and retain both Gateway 0.3.3 and 0.4.0 compatibility pairs.
- Use canonical no-slug issue branches for existing-consumer Template Update PRs, keeping immutable source identity in request and PR metadata.


## [1.1.2] - 2026-12-26

### Fixed
- Accept the schema-registered `update-policy-v1` reconciliation rule and route it through the existing digest-verified, fail-closed three-way merge.


## [1.1.1] - 2026-12-26

### Fixed
- Preserve the Gateway child v0.3.3 transition pair while Bootstrap v1.1.1 continues to desire the v0.4.0 child pin, allowing existing consumers to reconcile without weakening protocol or task-contract validation.

## [1.1.0] - 2026-12-26

### Added
- Reconcile previously applied destination-local edits with the exact prior Bootstrap source commit, verifying the recorded source digest and merging only disjoint UTF-8 line changes.
- Record pristine source digests separately from merged destination content so later releases retain a verifiable three-way base.
- Preserve untracked branch-governance files byte-for-byte and record their `repository-owned` ownership; overlapping, missing, or unverifiable bases remain blocked.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. The source release remains PENDING_GATEWAY until the exact Gateway GH-021 source pin and runtime compatibility are independently verified.


## [1.0.15] - 2026-12-26

### Fixed
- Generate deterministic, source-bound consumer update branches and include the explicit destination Issue reference in generated PRs, while preserving Bootstrap's self-adoption branch policy.
- Serialize and bound the shared branch-name enforcement workflow so consumer validation remains read-only and respects destination governance.

### Compatibility
- Preserve manifest schema v2, Gateway request protocol v1, and Task-v1. The source release remains PENDING_GATEWAY until the exact Gateway GH-021 source pin and runtime compatibility are independently verified.

## [1.0.14] - 2026-12-26

### Fixed
- Honor consumer-specific branch validators in pre-tool, create-event, and pull-request enforcement; support `scripts/policy.py` consumer validators, keep detection read-only, route branch deletion through Gateway GH-005, and skip safely during first installation.

## [1.0.13] - 2026-12-25

### Fixed
- Register Gateway 0.4.0's exact immutable child source against the byte-identical verified 0.3.3 capability snapshot, restoring fail-closed Template Update Preview for current consumers.
- Correct the supported stable pair to Bootstrap 1.0.13 with Gateway 0.4.0; Bootstrap 1.0.12 did not contain the required 0.4.0 source mapping and is not listed as a supported pair.

## [1.0.12] - 2026-12-25

### Fixed
- Accept the exact Gateway App bot as the author of terminal result attestations and authenticate public Gateway API reads with the workflow token.
- Pin the Bootstrap component commit to an ancestor of the release tag so tag-bound source distributions can be built reproducibly.

## [1.0.11] - 2026-12-25

### Fixed
- Restore bounded Gateway result-comment polling in initialization attestation; accept a terminal dispatch result while its Gateway Issue remains open, avoiding a circular wait.

## [1.0.10] - 2026-12-25

### Fixed
- Validate exact Gateway permission and workflow-dispatch result payloads without polling Apply-run completion.
- Accept Gateway's terminal dispatch issue lifecycle and keep the 15-minute permission freshness invariant.
- Bound Gateway result-comment polling to avoid unauthenticated API request bursts during concurrent initialization.


## [1.0.9] - 2026-12-25

### Fixed
- Allow existing schema-v2 consumers without destination component-compatibility files to pass read-only Preview, while rejecting partial destination compatibility pairs.
- Keep Preview non-mutating; no compatibility files are added to target repositories as a side effect.


## [1.0.8] - 2026-12-25

### Fixed
- Clarify that central Gateway Issue Inbox execution uses ordinary authenticated GitHub Issue create/read operations; no dedicated Gateway tool or MCP server is required.
- Treat a missing direct privileged connector mutation as a Gateway routing signal, not a tooling blocker, while retaining the required privacy, authorization, capability, and read-back checks.

## [1.0.7] - 2026-12-25

### Fixed
- Reuse suitable Issue-linked branches and open PRs instead of creating redundant branches; common repair, session-loss, workspace, and cleanup conditions do not justify replacement refs.


## [1.0.6] - 2026-12-25

### Added
- Install the Branch Naming Skill and pre-tool branch-name enforcement hooks for Codex and GitHub Copilot, using one shared validator and actionable denials before supported agent tool calls.
- Publish the canonical branch naming instructions, host hook configurations, validator adapter, and managed distribution metadata to Bootstrap consumers.

### Changed
- Keep the GitHub create-event workflow as a last-resort post-create detector rather than primary branch-name enforcement. Hosted GitHub connector surfaces without repository command hooks continue to rely on the Skill instructions.
- Register the exact Bootstrap 1.0.6 and Gateway 0.3.3 compatibility pair for downstream installation.

## [1.0.5] - 2026-12-24

### Added
- Register `update-policy-v1` as a path-bound migration for the additive manifest schema update-policy contract.
- Include the exact Bootstrap 1.0.3 schema as a verified migration base so Gateway can classify and reconcile the change safely.

### Compatibility
- Preserve the default compatible-update policy while allowing enrolled destinations to opt out or disable automatic merging.

## [1.0.4] - 2026-12-24

### Added
- Define a versioned destination update policy in manifest schema v2, enabled by default for compatible updates and registered migrations.
- Install the safe update policy during template initialization while preserving destination opt-out and auto-merge restrictions.

### Security and compatibility
- Require exact Preview/Apply binding and destination required checks for automatic updates; breaking, unknown, and destructive changes remain outside automatic channels.

## [1.0.3] - 2026-12-24

### Fixed
- Correct the Bootstrap functional source revision in release metadata so the tag-bound distribution verifies the exact merged source snapshot.
- Preserve the canonical issue-only branch naming and personal-account post-create cleanup introduced in 1.0.2.
- Retain the previously published Bootstrap 1.0.1 and Gateway 0.3.3 compatibility pair.

### Compatibility
- The immutable v1.0.2 tag is retained but has no GitHub Release because its distribution provenance was invalid. Version 1.0.3 is the first publishable release containing this branch enforcement implementation.


## [1.0.2] - 2026-12-24

> Unreleased candidate: its tag is retained for audit, but no GitHub Release was published because the functional source SHA was incorrect.

### Added
- Add a create-event branch-name enforcement workflow for personal and non-Enterprise repositories, with verified post-create cleanup, tag exclusion, and default-branch protection.

### Fixed
- Make Bootstrap initialization detect when GitHub metadata branch-name Rulesets are unsupported and report the actual enforcement mode instead of claiming the Ruleset was installed.
- Align the canonical issue-only branch grammar across Bootstrap and Gateway; reject slugs and arbitrary suffixes.

### Compatibility
- The personal-account workflow is post-create cleanup, not server-side pre-create rejection. Gateway's pre-create guard is a separately versioned capability; the release distribution descriptor remains `PENDING_GATEWAY` until independently qualified.


## [1.0.1] - 2026-12-24

### Fixed
- Preserve all three pinned Gateway source-contract values in read-only adoption Preview, including routing-document migration bases, preventing Gateway-enabled Preview from failing during contract loading.


## [1.0.0] - 2026-12-24

### Breaking
- Replace slugged and `work/issue-N-execution` task refs with the single canonical primary form `<type>/issue-N`. New refs must not include a slug, source SHA, agent/session name, date, title fragment, or arbitrary suffix.
- Permit only same-type Recovery refs of the form `<type>/issue-N-recovery-K`, where K is a positive integer. The branch type is derived from the Conventional Issue title and remains fixed for the Issue lifecycle.
- Make Pending Work's `claim_branch` nullable when evidence is ambiguous or an Issue title cannot safely determine a branch type; consumers must stop rather than invent a name.
- Reject legacy slugged and `work/` names for new pull requests. Preserve historical refs and already-open PRs without mass renaming; finish or explicitly resume those exact refs.

### Added
- Centralize primary and Recovery naming, Issue-title type mapping, and Recovery-chain selection in the shared Pending Work contract.
- Verify the live Issue, its title-derived branch type, and the same-Issue PR reference in the PR branch gate.
- Add a migration guide for existing repositories and in-flight work: [Branch naming migration for Bootstrap 1.0.0](docs/migrations/1.0.0-branch-naming.md).

### Changed
- Make Adoption, manifest migration, Template Update, and self-adoption branch producers deterministic and independent of source revision hashes.
- Align issue-naming, branch lifecycle, Pending Work schema, contributor guidance, CI, tests, and Bootstrap-managed manifest digests with the same contract.

### Compatibility
- The manifest schema remains v2 and the Gateway request/task protocols remain `gateway-request:v1` / `task-v1`; the exact Bootstrap 1.0.0 + Gateway 0.3.3 pair is declared in the component compatibility matrix.
- Historical component combinations remain recorded where their schema and protocol contracts remain valid. Gateway qualification and self-adoption are a separate verified handshake; this source release does not claim that Gateway has already accepted the new source.

## [0.3.0] - 2026-12-24

### Added
- Define a deterministic Issue branch identity: `<type>/issue-N`, independent of title slugs, source revisions, agents, sessions, or dates.
- Add same-type numbered Recovery refs for genuinely unrecoverable primary branches, while preserving exact legacy refs for in-flight historical work.

### Changed
- Make the Issue title's Conventional type the immutable branch type and align adoption, migration, template-update, Pending Work, CI, Skills, docs, and manifest-managed digests with the same contract.
- Reject new slugged, `work/`, `agent/`, and unsupported human branch refs. Existing refs are not mass-renamed or deleted.

### Compatibility
- Existing open work and historical refs remain resumable; consumers should adopt this contract only through a reviewed Preview/Apply rollout after checking their own branch inventory. No consumer is updated by this source release.
- Gateway runtime acceptance for this exact Bootstrap source remains independently gated and must be reported by the generated compatibility descriptor.

## [0.2.26] - 2026-12-23

### Fixed
- Register the immutable Gateway v0.2.1 capability migration base so existing adopters with that exact child pin can be upgraded without guessing or overwriting destination-owned capability notes.


## [0.2.25] - 2026-12-23

### Fixed
- Bind the published Bootstrap component source to a commit reachable from the immutable release tag, preserving the Gateway v0.3.3 capability snapshot qualification fix.


## [0.2.24] - 2026-12-23

### Fixed
- Register the immutable Gateway v0.3.3 child capability source against its exact verified installation-template snapshot, restoring read-only Template Update Preview qualification for Bootstrap v0.2.23 consumers.


## [0.2.23] - 2026-12-23

### Fixed
- Pin the Gateway Child locator and Skill lock to the post-publication, self-pinned Gateway v0.3.3 source commit. The v0.3.3 release tag itself predates its self-pin promotion and is not used as the child source.
- Mark the unpublished v0.2.22 / Gateway v0.3.2 pair superseded; preserve its immutable tag without publishing a release.
- Keep the release-time immutable Gateway VERSION validator and compatibility descriptor in the distribution.


## [0.2.22] - 2026-12-23

### Fixed
- Align the Gateway child locator and Skill lock version with the immutable pinned Gateway v0.3.2 source. The prior v0.2.20 and v0.2.21 release snapshots carried a mismatched Skill lock and therefore failed closed during Gateway Child qualification.
- Add regression coverage for the relationship between the Gateway source VERSION and the Bootstrap-owned child lock.

### Compatibility
- Preserve the immutable v0.2.20 and v0.2.21 releases unchanged. New Template Update requests should use v0.2.22 only after Gateway independently qualifies this release source.


## [0.2.21] - 2026-12-23

### Added
- Publish a deterministic `bootstrap-compatibility.json` descriptor in the tag-bound source distribution, separating immutable release/tag commit from the functional Bootstrap source commit and declaring the existing-consumer Template Update protocol.
- Include the descriptor in SHA256SUMS so Gateway can verify release provenance before generating its own compatibility PR.

### Compatibility
- The descriptor reports `PENDING_GATEWAY`; Bootstrap publication remains independent of Gateway availability. Existing-consumer Preview is eligible only after Gateway independently accepts this exact immutable source and publishes a compatible Gateway release.


### Added
- Define and begin implementing a pull-based Bootstrap release compatibility descriptor so Gateway can reconcile existing-consumer Template Update support without cross-repository write credentials or blocking Bootstrap publication (tracked by #960).

## [0.2.20] - 2026-12-23

### Added
- Adopt Gateway v0.3.2 GH-005 single-run batch branch cleanup for eligible public same-owner targets (up to 100 refs), with shared inventory, independent per-ref outcomes, and the guarded single-ref fallback.

### Fixed
- Align the Gateway child locator, Skill lock, request-schema fixture, capability-base registry, and Bootstrap manifest with immutable Gateway v0.3.2 source and Skill v0.2.3.
- Preserve exact historical Gateway migration bases and update branch-lifecycle guidance to use one Gateway workflow dispatch for eligible bulk cleanup.

### Compatibility
- The Gateway v0.3.2 compatibility pair supports existing-consumer template-update Preview/Apply. Gateway v0.3.2's separate initial-adoption Preview allowlist remains pinned to Bootstrap v0.2.19; Gateway Inbox initial adoption from v0.2.20 requires a later Gateway schema update (the direct Connector adoption path is unaffected).

## [0.2.19] - 2026-12-22

### Fixed
- Preserve the exact historical .github/agent-tasks/inspect.sh snapshot as repository-owned during initial adoption, retaining destination bytes and mode and failing closed on any unrecognized edit (tracked by #945).

## [0.2.18] - 2026-12-22

### Fixed
- Preserve the complete three-value Gateway source-contract return tuple in initial-adoption Apply, preventing a post-Preview unpacking exception and keeping the pinned migration contract intact (tracked by #939).

## [0.2.17] - 2026-12-22

### Fixed
- Validate Bootstrap package dependency closure against candidate installs even when an unrelated destination collision blocks the all-or-nothing adoption plan, so package diagnostics do not cascade into false missing-file/link errors (tracked by #935).
- Reconcile the legacy read-only inspect task from its exact historical Bootstrap baseline, safely normalizing its equivalent bounded-listing command and executable mode without treating the old template copy as an unknown customization.

## [0.2.16] - 2026-12-22

### Fixed
- Align managed pending-work documentation with the job-level serialized refresh writer contract; explicitly prohibit workflow-level cancellation that can interrupt the shared writer queue.

## [0.2.15] - 2026-12-22

### Fixed
- Validate the externally-managed Gateway capability document's file-level reconciliation migration ID against the registered migration set, independently of the child-bundle migration ID, while retaining exact current-file and immutable-base digest checks.

## [0.2.14] - 2026-12-22

### Fixed
- Resolve customized Gateway capability-document reconciliation from the manifest's exact immutable base while independently verifying current destination and child-bundle digests; preserve destination-owned extensions and fail closed on mismatched provenance.
- Validate the current VERSION has exactly one dated, correctly ordered CHANGELOG heading before release metadata can merge or a distribution artifact can be built.

## [0.2.11] - 2026-12-21

### Fixed
- Read destination-owned `.github/workflows/agent-task.yml` bytes only for normalized manifest contract reconciliation, preserving owner-managed and repository-owned workflow content and excluding it from the Bootstrap write set.

## [0.2.10] - 2026-12-21

### Fixed
- Preserve the prior Gateway child-bundle source digest for destination-owned capability documents while updating only externally-managed child files.
- Preserve the Task workflow fingerprint from exact destination bytes when the workflow is owner-managed or repository-owned, without modifying that workflow.
- Fail closed when destination-owned workflow bytes or preserved child-bundle digest evidence is missing or invalid.

## [0.2.9] - 2026-12-21

### Fixed
- Preserve destination-owned Gateway capability documents byte-for-byte and retain their `owner-managed` or `repository-owned` manifest ownership during composite Template Update. Continue updating only Gateway artifacts explicitly owned by the Gateway child contract, and fail closed on missing protected files or conflicting ownership.

## [0.2.8] - 2026-12-21

### Fixed
- Preserve customized Gateway capability documents up to 65,536 bytes during Template Update reconciliation, while failing closed when the document exceeds the explicit bound. This keeps large adopter-owned content intact without weakening ownership or conflict checks.

## [0.2.7] - 2026-12-21

### Fixed
- Correct the Gateway v0.2.0 normalized Task-v1 workflow digest to match the exact immutable template at commit `3a4c433942f0f35d253efb3114a7ec351d3f075b`. Preserve the historical Bootstrap/Gateway compatibility pairs and publish the corrected Bootstrap manifest as v0.2.7.

## [0.2.6] - 2026-12-21

### Fixed
- Register the immutable Gateway v0.2.0 child capability snapshot so Template Update Preview validates the exact Gateway source pinned by the Bootstrap manifest.

### Fixed
- Register the immutable Gateway v0.2.0 child capability snapshot so Template Update Preview can validate the exact Gateway source pinned by the Bootstrap manifest.

## [0.2.5] - 2026-12-21

### Fixed
- Preserve the functional Bootstrap component SHA from the immutable source manifest and compatibility matrix during Template Update. Keep the release metadata commit in apply provenance so GH-021 Preview and Apply validate against the exact component compatibility contract.

## [0.2.4] - 2026-12-21

### Fixed
- Bind existing Template Update pull-request ancestry and the destination merge-policy snapshot into the canonical plan and digest. Validate merge methods, linear-history requirements and applicable ruleset IDs fail-closed so GH-021 Preview and Apply cannot diverge.
- Include the previously tagged but unpublished v0.2.3 runtime policy overlay and Gateway v0.2.0 child-skill pin updates. Keep the immutable v0.2.3 tag unchanged and unpublished.

## [0.2.3] - 2026-12-21

### Fixed
- Keep the Task-v1 Personal-owner runtime policy overlay in the runner temporary directory without modifying the canonical checked-out policy. Resolve the runtime file through Gateway v0.2.0's bounded policy-path contract and verify that the canonical policy digest remains unchanged.
- Pin the Gateway child Skill to the immutable Gateway v0.2.0 release source and normalize the adopter workflow against the exact v0.2.0 Task-v1 template.

## [0.2.2] - 2026-12-21

### Added
- Manage the canonical v2 manifest schema in immutable Bootstrap updates so adopters receive the `repository_administration` contract.
- Preserve repository-owned domain Skills in the shared catalog while keeping their package content and ownership local to each destination.
- Authorize the authenticated owner of Personal repositories for existing Task-v1 tasks through an ephemeral runtime policy overlay; keep canonical template and manifest allowlists empty.

### Fixed
- Format the Pending Work helper to the documented 100-column limit and prevent pre-merge refresh attempts from invoking a helper that has not yet reached the default branch.
- Correct the historical 0.2.1 source-snapshot reference below to the exact SHA recorded in the immutable v0.2.1 GitHub Release; the published v0.2.1 tag and Release remain unchanged.
- Reject Template Update plans when the immutable source commit's `VERSION` file and Bootstrap manifest component version disagree or are missing.

## [0.2.1] - 2026-12-19

### Changed
- Promote the reviewed Bootstrap 0.2.1 source snapshot `8d648c91cca290e0b238747093491fce6d87f764` to stable with the Gateway 0.1.2 child Skill pinned at immutable release commit `3ea399043c2cddc7610c15ce75771ba18af09a49`.
- Publish the exact stable compatibility pair Bootstrap 0.2.1 + Gateway Skill 0.1.2 while preserving Bootstrap 0.2.0 + Gateway Skill 0.1.1 as a historical supported pair.


## [0.2.1-rc.1] - 2026-12-19

### Changed
- Pin the Gateway child Skill to stable Gateway 0.1.2 at immutable release commit `3ea399043c2cddc7610c15ce75771ba18af09a49`; the Skill now resolves the GH-021 primary Bootstrap source from the immutable capability catalog and cross-checks the request schema and executable source pin.
- Record the Bootstrap 0.2.1-rc.1 + Gateway 0.1.2 compatibility candidate while preserving the immutable Bootstrap 0.2.0 + Gateway 0.1.1 pair.


## [0.2.0] - 2026-12-19

### Changed
- Promote the verified Bootstrap RC5 source snapshot `55535d6d903129dbbea218d9b4f1e005da16bf8f` to stable v0.2.0 with the stable Gateway v0.1.1 child pin.
- Record the stable Bootstrap 0.2.0 + Gateway 0.1.1 compatibility pair while retaining all historical development and RC migration bases.


## [0.2.0-rc.5] - 2026-12-19

### Changed
- Pin the Gateway child to stable Gateway v0.1.1 at immutable release commit `5b34eb3008920a73ecaa1c714e2593ffe5b271e4`; retain RC5 and all older child refs as historical compatibility bases.
- Bind the Bootstrap component identity to frozen RC4 source snapshot `72f917ac2071e26f844f4fe1925f4413095052fc` and add the Bootstrap 0.2.0-rc.5 + Gateway 0.1.1 compatibility pair.


## [0.2.0-rc.4] - 2026-12-19

### Changed
- Standardize Bootstrap publication on one Gateway GH-008 request that creates/verifies the immutable tag, builds and verifies the exact tag-bound distribution, and publishes the GitHub Release with checksummed assets.

## [0.2.0-rc.3] - 2026-12-19

### Added
- Add the project-execution-specification Skill and canonical template; initialize missing `docs/EXECUTION-SPECIFICATION.md` while preserving owner-authored specifications.

## [0.2.0-rc.2] - 2026-12-19

### Fixed
- Bind each adopter's Bootstrap self-component commit to the exact immutable source SHA applied by Template Update Preview/Apply.
- Bind Gateway 0.1.1-rc.5 capability reconciliation to the exact final templates/agent-capabilities.md snapshot (blob 66a3344…, SHA-256 b14c433…); keep the older RC2 and pre-release RC5 snapshot (blob eaeb92a…, SHA-256 28c7813…) registered only for their historical immutable commits.

## [0.2.0-rc.1] - 2026-12-18

### Added
- Add a fail-closed repository-administration evidence recorder and fleet report. Persist exact audit/terminal evidence, retain `NOT_CONFIGURED` and `UNKNOWN` states, and mark reconciliation `APPLIED_VERIFIED` only after terminal GH-024 success plus independent read-back.

### Fixed
- Require the exact consumer capability source `templates/agent-capabilities.md`; reject the Gateway repository-root self-document and register the RC4 self-document only as a legacy migration base.
- Require the canonical Gateway primary source pin for new GH-021 Template Update previews and upgrade stale Gateway child installations before Bootstrap Template Update.
- Pin the Bootstrap Gateway instance and child Skill lock to immutable Gateway RC5 release commit `fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc` (`0.1.1-rc.5`) and migrate legacy RC4 self-document copies to the standard consumer template.
- Align the desired Gateway child pin to the verified `0.1.1-rc.3` source, register its exact Skill identity and shared capability/routing snapshots, and retain RC2/RC1 pins as historical migration bases.
- Register the exact Gateway v0.1.1-rc.1 immutable capability base, including its Skill and capability-catalog blob identities, so Template Update can reconcile that current pin while preserving target-local content and failing closed on unknown refs.
- Backfill the repository-administration desired-state contract into legacy schema-v2 adopters during Template Update without copying source observations or reconciliation evidence; preserve any existing destination administration state.

## [0.1.0] - 2026-12-17

### Added
- Publish the first stable Bootstrap release with tag-bound source archives, a release manifest, and a SHA256SUMS integrity file.
- Pin the Gateway child to stable Gateway v0.1.0 at immutable release commit `86ae19a2c69c68d4b313d5480046d1590668b8ba`, including the matching Gateway Skill v0.1.0 and exact child-source registry entry.
- Add the supported stable compatibility tuple Bootstrap v0.1.0 + Gateway v0.1.0.

### Changed
- Promote the Bootstrap component matrix and self-adopter manifest to stable v0.1.0 while retaining the exact dev39 self-adoption provenance as the source snapshot.
- Require self-adoption candidate commits to postdate immutable source Release publication, so only a release that already existed when the candidate was created can be selected as its prior source.
- Document the dev39 self-adoption rule: an immutable prior release may be an ancestor of the destination while the manifest-only update preserves all current managed file contents.
- Keep Gateway child pins distinct from historical RC7/RC5 refs; stable v0.1.0 reuses only the byte-identical capability document snapshot and records its own exact Skill blob.

### Fixed
- Resolve byte-identical historical Gateway capability-base aliases by exact content and shared migration semantics; retain fail-closed behavior for incompatible aliases.
- Pin the stable Gateway child capability digest and Skill blob to the exact v0.1.0 release source before reconciliation.

## [0.1.0-dev.39] - 2026-12-17

### Changed
- Upgrade the canonical Gateway child bundle to immutable Gateway source `aa4152fa0b4193078e78c1803b32bb343f19f3f8` / `0.1.0-rc.7`, including the GH-026 guarded default-branch update guidance.
- Refresh the Bootstrap/Gateway compatibility contract and RC7 child-bundle regression checks.

## [0.1.0-dev.38] - 2026-12-16

### Fixed
- Make the portable Branch Lifecycle Skill follow each target repository's branch-naming policy and executable validator; scope the Bootstrap execution-branch example to repositories that explicitly adopt it.

## [0.1.0-dev.37] - 2026-12-16

### Fixed
- Preserve stronger persistent Gateway Task-v1 qualification and its child-bundle attestation when read-only child validation runs; store read-only qualification evidence separately and replace persistent qualification only with an equal-or-stronger Task-v1 grant.
- Inspect repository merge methods and active base-branch rulesets before existing-PR updates; use a single-parent commit when the destination base is already an ancestor and block incompatible rebase-only/linear-history updates before writes.

## [0.1.0-dev.36] - 2026-12-16

### Fixed
- Migrate only RC5-generated Gateway skill-lock pins that match the exact immutable base; preserve unknown operator customization and fail closed on mismatches.

## [0.1.0-dev.35] - 2026-12-16

### Added
- Add an explicit Gateway evidence model that separates the consumer's immutable pin, current Gateway source, and exact deployed runtime SHA.
- Document safe diagnosis of Actions check-suite startup failures when no jobs or job-level logs exist, with exact evidence and escalation boundaries.

### Fixed
- Require runtime route/schema/handler verification and protocol compatibility before Gateway requests; mutations beyond a pinned consumer Skill require reviewed compatibility.

## [0.1.0-dev.34] - 2026-12-16

### Fixed
- Keep the read-only Gateway child qualification limited to `contents:read`; do not block Template Update on `actions:write` merely because target-local inspect, test, or build task types are enabled. Workflow-dispatch permissions remain separately qualified for operations that actually dispatch workflows.

## [0.1.0-dev.33] - 2026-12-16

### Added
- Document completion-driven, fail-closed `workflow_run` merge gates with exact PR/head/base correlation and safe post-merge verification.
- Build deterministic source archives with a release manifest and SHA256SUMS from the exact version tag; leave Release creation and asset publication to Gateway GH-008.

### Fixed
- Register the exact historical Gateway RC5 capability template used by existing adopters without aliasing distinct immutable refs.
- Remove ShellCheck SC2016 and whitespace failures from the managed pending-work templates without weakening workflow validation.

- Apply explicitly declared, SHA-256-verified three-way migration rules during Template Update, preserve disjoint adopter changes, and keep overlapping or unverifiable drift blocked.

- Persist verified Gateway child source, qualification, and all three externally-managed file digests in adopter manifests before the composite plan digest; fail closed when task-dispatch permissions are insufficient.

## [0.1.0-dev.32] - 2026-12-15

### Added
- Define a mandatory dedicated-host execution boundary: deliver only immutable bundles or digest-pinned images, prohibit repository clone, checkout, and worktrees on the host, clean temporary inputs, and upload verified evidence to durable storage.

## [0.1.0-dev.31] - 2026-12-15

### Fixed
- Report a reconciled consumer-owned `trusted_actor_ids` policy as `PRESERVED_CUSTOMIZATION` in Template Update Preview, keeping per-file decisions and verification counts consistent without rewriting the policy.
- Teach branch-lifecycle producers to include `replacement_pr_number` when a separate merged replacement PR proves exact preservation of all branch-specific changed paths.

## [0.1.0-dev.30] - 2026-12-15

### Fixed
- Report generated Gateway child fields as planned updates and preserve owner-managed destination paths consistently in Template Update Preview.
- Keep blocked destination states as hard conflicts and add regression coverage for generated, preserved, and blocked path decisions.

## [0.1.0-dev.29] - 2026-12-14

### Fixed
- Require GH-005 child deletion evidence to identify the exact ref, full expected SHA, protected default branch, and full default SHA inside `lifecycle_evidence`.
- Reject generic lifecycle evidence and add regression coverage for branch-specific dependency and unique-content review.

## [0.1.0-dev.28] - 2026-12-14

### Fixed
- Preserve an already-qualified immutable Gateway locator and companion Skill lock as a read-only no-op, including harmless JSON serialization differences.
- Keep mismatched locator/lock pairs and unexpected identity fields fail-closed; retain the adopter's original bytes and file modes.
- Add exact-head regression coverage for current pins, mismatches, and destination customization.
- Register the immutable Gateway dev39 capability base so existing-adopter Template Update Preview resolves the exact locator and Skill lock before content-hash fallback.

### Fixed
- Register the immutable Gateway dev32 capability base so composite updates can safely recognize consumers on that exact Gateway ref.

### Changed
- Make the portable Branch Lifecycle Skill follow each target repository's branch-naming policy and executable validator; scope the Bootstrap execution-branch example to repositories that explicitly adopt its execution branch.

### Fixed
- Remove a legacy stale manifest field from Gateway compatibility pins while preserving exact immutable refs and source blobs.

### Fixed
- Support Gateway child capability documents up to 65,536 bytes during Template Update reconciliation; preserve custom content and fail closed above the bound.

