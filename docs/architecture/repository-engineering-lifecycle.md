# Repository Engineering Lifecycle Manager

**Status:** Accepted product direction; implementation is tracked by [program issue #19](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/19).  
**Decision date:** 2026-12-07  
**Scope:** `commands`, `github-repository-bootstrap`, `github-agent-gateway`, and adopting GitHub repositories.

## 1. Context and problem

The repository already provides useful bootstrap, governance, policy validation, a constrained GitHub Agent Gateway, and a manifest containing source pins and verification evidence. Those capabilities are a foundation, not yet a complete lifecycle product.

A reliable repository engineering system must cover the whole operational lifecycle: discover, plan, audit, apply, verify, version, upgrade, detect drift, recover, and retire. A one-time installer does not provide sufficient compatibility guarantees or safe long-term maintenance.

The product direction is therefore to evolve this repository into a **Repository Engineering Lifecycle Manager**. It manages repository engineering standards as versioned, verifiable, ownership-aware state.

## 2. Product vision and boundaries

### 2.1 Core promise

A maintainer can adopt and maintain a defined engineering profile in an existing or new GitHub repository through repeatable, explainable, and reversible operations, with evidence tied to immutable source revisions.

### 2.2 GitHub-native architecture

Use GitHub-native capabilities as the control plane:

- GitHub REST/GraphQL APIs for repository discovery, contents, settings, rulesets, refs, and read-back verification.
- GitHub Actions for policy checks, constrained Gateway tasks, conformance tests, and release workflows.
- Git tags and Releases for immutable component versions and release assets.
- Repository manifests and release metadata for desired state, source pins, ownership, and evidence.
- GitHub artifact attestations where supported and appropriate for distributable artifacts.

**No mandatory external server, hosted control plane, database, or paid service is part of the baseline architecture.** A future external service would require a separate ADR proving a concrete need that GitHub-native capabilities cannot satisfy.

### 2.3 Component responsibility boundaries

| Component | Owns | Must not own |
|---|---|---|
| `commands` | Canonical skills, policy definitions, reusable contracts, templates, and task implementations | Target repository state or bootstrap execution history |
| `github-repository-bootstrap` | Installer/CLI, discovery, audit/apply planning, manifest, migrations, verification, upgrade and recovery orchestration | Arbitrary task execution or application-specific runtime behavior |
| `github-agent-gateway` | Narrow, allowlisted execution of declared inspect/test/build-like tasks against validated repository revisions | Owner credentials, unrestricted shell, secrets, repository administration, arbitrary user-supplied commands |
| Target repository | Repository-owned code/docs/configuration and owner-authorized settings | Hidden mutable dependency on an unpinned `main` branch |

Each component has an independent release lifecycle. Their contracts are connected by explicit compatibility metadata, not by assuming that their version numbers move together.

## 3. Accepted engineering principles

1. **Idempotency:** repeating the same operation against unchanged state produces no additional changes.
2. **Non-destructive behavior:** existing user work and stronger repository protections are preserved.
3. **Ownership-aware mutation:** only explicitly managed paths/settings may be changed automatically.
4. **Fail-closed verification:** missing, stale, ambiguous, or mismatched evidence never counts as success.
5. **Reproducibility:** installation and upgrades use immutable tags/SHAs and verifiable digests.
6. **Least privilege:** every workflow and API operation receives only the permissions it needs.
7. **Explicit lifecycle states:** prepared, applied, verified, drifted, blocked, and recovery-required states are distinguishable.
8. **Evidence over claims:** success is linked to exact commits, workflow runs, API read-back, and artifact digests.
9. **Human ownership for privileged changes:** settings changes require the authenticated repository owner/admin context and must not be delegated to the Gateway.
10. **No bypass as a product feature:** protected branches, required checks, and repository policies are respected.

## 4. Versioning and compatibility decisions

### 4.1 Independent SemVer streams

Use Semantic Versioning for each component's public contracts:

- `commands`: skill, policy, template, and task-contract versions.
- `github-repository-bootstrap`: CLI/installer behavior, manifest schema contracts, and lifecycle operation semantics.
- `github-agent-gateway`: workflow interface, task request schema, task allowlist, and execution/security contract.

MAJOR denotes incompatible public-contract changes; MINOR denotes backward-compatible functionality; PATCH denotes backward-compatible fixes. Pre-release identifiers are used for explicitly non-stable releases.

Published version tags and release assets are immutable. Corrections require a new version; never move or overwrite a published version tag.

### 4.2 Compatibility matrix

Maintain a machine-readable compatibility matrix that declares supported combinations of the three components, manifest schema versions, and relevant GitHub API/workflow contracts. CI must validate the matrix and test supported combinations. Unsupported combinations must be rejected with actionable diagnostics rather than guessed or silently upgraded.

### 4.3 Immutable inputs

An installation or upgrade plan must resolve every component to a release tag and commit SHA (and artifact digest where applicable). A moving branch such as `main` may be used for development discovery, never as the reproducible production install input.

### 4.4 Deprecation

Document deprecation policy, minimum supported versions, migration path, and removal window for every public contract. A compatibility break requires a MAJOR version and migration guidance.

## 5. Manifest and state model

The manifest evolves from a mostly observational bootstrap record into a versioned state contract. Keep these concepts distinct:

- **Desired state:** selected profile and pinned component contracts.
- **Observed state:** current repository files, settings, workflows, and protection configuration.
- **Applied state:** exact operations previously completed by the bootstrap manager.
- **Ownership:** whether each managed path/setting is bootstrap-managed, owner-managed, or repository-owned.
- **Evidence:** immutable source revisions, content digests, exact-head workflow runs, API read-back, and verification timestamps.

### 5.1 Schema evolution

- Publish a JSON Schema for each supported manifest schema major.
- Provide deterministic, ordered migrations from supported older schemas.
- Reject unknown future schema versions without mutation.
- Record migration checkpoints so interrupted migrations can resume safely.
- Never claim verified state unless the corresponding read-back succeeded.

### 5.2 Drift and apply plans

Audit is read-only and produces a deterministic desired-vs-observed diff. Apply consumes an explicit plan and mutates only paths/settings the manager owns. Conflicts with user modifications or stronger protections are surfaced for resolution, not silently overwritten.

## 6. Security and supply-chain decisions

- Maintain a workflow permission inventory and use least-privilege token permissions.
- Keep Gateway execution allowlisted and schema-validated; never accept arbitrary shell text.
- Validate repository identity, trusted actor identity, event origin, branch, PR linkage, target SHA, and exact-head checks before task execution or privileged follow-up.
- Keep owner-authorized settings changes outside Gateway tasks.
- Do not expose secrets to untrusted pull-request code.
- Pin third-party Actions to immutable commit SHAs and define a controlled update process.
- Attach digest-linked provenance/attestations to release artifacts when supported; independently verify the attestation subject and source relationship.
- Document limitations where a component has no distributable artifact or where an attestation mechanism does not apply.

## 7. Testing and conformance strategy

Test behavior, not only code paths. The suite must cover:

- Unit and contract tests for manifest parsing, schema validation, SemVer resolution, compatibility, policy evaluation, and migration logic.
- Integration tests in disposable repositories or isolated fixtures.
- Profiles for new repositories, existing repositories, strict governance, minimal configuration, and custom workflows.
- Idempotent repeated runs and deterministic audit output.
- Negative cases: wrong actor/repository/ref/SHA, stale or absent checks, insufficient permissions, unsupported task/schema/version, API errors, rate limits, and content conflicts.
- Failure injection: interrupted apply, partial migration, permission changes, and recovery.
- Exact commit SHA and workflow run evidence for CI acceptance.

Integration tests must not mutate production repositories. Test cleanup must be bounded and safe.

## 8. Release engineering

Each component receives an independently versioned release process with:

- Validated SemVer tag and package/manifest consistency.
- Changelog and release notes.
- Only the artifacts the component actually promises to distribute.
- Checksums and immutable release assets.
- Provenance/attestation and verification instructions where applicable.
- Least-privilege release workflows and immutable Action pins.
- A release acceptance test before promotion.

An unsupported build path must be reported as unsupported, not represented as a successful build. Failed releases must not publish misleading partial or `latest` metadata.

## 9. Upgrade, recovery, rollback, and retirement

Upgrade is a planned state transition, not a blind file copy:

1. Discover current versions and observed state.
2. Validate compatibility and permissions.
3. Produce a dry-run plan and conflict list.
4. Capture relevant bootstrap-owned state and migration checkpoints.
5. Apply ordered, idempotent migrations.
6. Read back and verify the resulting state.
7. Record exact evidence and resulting manifest.

Recovery must be possible without an external database. Resume interrupted operations safely. Rollback may restore only state owned by the bootstrap manager; it must never revert user-owned files or silently remove stronger protections. Ambiguous/destructive cases stop with actionable manual-resolution guidance.

Retirement/uninstall must be explicitly scoped, previewed, ownership-aware, and separately verified; it is not an implicit side effect of upgrade.

## 10. Delivery roadmap and dependency order

The implementation is divided into eight GitHub workstreams:

| Workstream | Scope | Issue |
|---|---|---|
| E1 | Architecture, ADRs, threat model, lifecycle boundaries | [#20](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/20) |
| E2 | Independent SemVer, immutable releases, compatibility matrix | [#21](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/21) |
| E3 | Manifest schema, desired state, ownership, drift, migrations | [#22](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/22) |
| E4 | Least privilege, Gateway hardening, supply-chain evidence | [#23](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/23) |
| E5 | Conformance, integration, compatibility, and failure-mode tests | [#24](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/24) |
| E6 | Reproducible releases, checksums, attestations, verification | [#25](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/25) |
| E7 | Safe upgrade, interruption recovery, rollback | [#26](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/26) |
| E8 | Multi-repository pilots and operational readiness | [#27](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/27) |

Recommended order:

1. **Foundation:** E1 and E2. E5 may design fixtures in parallel, but public contracts should stabilize first.
2. **State and proof:** E3 and E5.
3. **Trust and releases:** E4 and E6.
4. **Operational completion:** E7 and E8.

The program issue #19 is the parent index and final completion gate.

## 11. Project management model

Use GitHub Issues as the durable work-item source and GitHub Projects as the execution view. The project should include:

- Status: Backlog, Ready, In Progress, Blocked, In Review, Done.
- Priority: P0, P1, P2, P3.
- Workstream/Epic relation and dependency links.
- Iteration/timebox only when actively scheduled.
- Target component and release milestone where meaningful.

Keep technical decisions in ADRs and acceptance criteria/evidence in issues. Avoid a manually updated status dashboard that duplicates live GitHub state. The project manager should schedule dependency-ready work, enforce WIP limits, and use exact-head evidence before moving work to Done.

## 12. Program definition of done

The lifecycle manager is considered complete only when:

- E1–E8 are closed with merged changes and linked evidence.
- All three components have independent immutable versions and a tested compatibility matrix.
- A clean install, audit-only run, repeat run, upgrade, drift detection, interrupted migration, recovery, rollback, and retirement path have been exercised in disposable test repositories.
- At least three materially different repository profiles pass the agreed pilot scenarios, with owner authorization.
- No user-owned files/settings are overwritten and no protection bypass is used.
- Release artifacts are digest-verifiable and provenance is verified where applicable.
- Installation, upgrade, troubleshooting, recovery, and retirement documentation is reproducible.
- No unresolved P0/P1 blocker remains.

## 13. Reference standards

These references inform the design; the project must still document which requirements are adopted and how each is tested.

- [Semantic Versioning 2.0.0](https://semver.org/)
- [SLSA specification v1.2](https://slsa.dev/spec/v1.2/)
- [GitHub Actions security hardening](https://docs.github.com/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)
- [GitHub artifact attestations](https://docs.github.com/actions/security-for-github-actions/using-artifact-attestations)
- [GitHub Actions workflow permissions and GITHUB_TOKEN](https://docs.github.com/actions/security-for-github-actions/automatic-token-authentication)

## 14. Explicitly deferred decisions

The following must be decided by an ADR only if implementation evidence creates a need:

- Whether a separate downloadable CLI binary is justified versus a Python/ shell-based installer.
- Whether provenance should target SLSA Build Level 2/3 or a narrower GitHub-native assurance claim.
- Exact deprecation support windows and release cadence.
- Whether future policy distribution needs signed bundles beyond immutable GitHub releases.

These are not reasons to introduce a hosted service now.
