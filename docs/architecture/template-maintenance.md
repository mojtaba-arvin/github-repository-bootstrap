# Template maintenance architecture

**Status:** Accepted decision  
**Decision date:** 2026-12-09  
**Parent:** [Program issue #19](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/19)

## Decision

This repository is a reusable GitHub repository template with a safe, explicit path for maintaining shared template-owned files. It is **not** a general-purpose repository lifecycle manager, fleet control plane, or hosted service.

The engineering goal is that many independent repositories can adopt the template and later receive deliberate shared improvements without requiring a redesign, silent overwrites, weaker governance, or new mandatory infrastructure.

## Context

A template is copied once, but its shared baseline can become stale. A one-time initializer is not enough for long-term maintenance. At the same time, a central fleet manager would introduce operational dependencies and complexity that are not required to solve the actual problem.

The repository already has a useful foundation: Gateway-backed initialization, manifest schema v2, explicit path ownership, immutable observation, deterministic audit/plan, and local create-only materialization. The missing core capability is a safe, reviewable update path for existing adopters.

## Boundaries and responsibilities

| Part | Responsibility | Explicit boundary |
|---|---|---|
| Repository Bootstrap | Template files, initialization, manifest, ownership, compatibility, audit, update planning, and proposing shared changes | Does not own application behavior, project files, or destination administration |
| GitHub Agent Gateway | Optional, allowlisted orchestration and identity/permission verification for supported GitHub operations | Not a runtime dependency; no arbitrary shell, destination secrets, or general repository administration |
| Adopting repository | Owns its code, docs, configuration, CI, settings, credentials, and final merge decisions | Remains independently usable if the template or Gateway is unavailable |

The destination repository must not need a live connection to this template to build or run its own application. Shared source revisions are inputs to explicit update operations only.

## Ownership contract

Every path is classified in the destination manifest:

- **bootstrap-managed:** eligible for a proposed shared update after source pin, compatibility, digest, and destination checks.
- **repository-owned:** owned by the adopting project; never automatically replaced.
- **owner-managed:** maintained by the destination owner or through separately authorized administration; never modified by template-file synchronization.

A file being present in the template does not by itself grant permission to overwrite it. Ownership must be explicit. A modified bootstrap-managed file is a conflict by default, not consent to discard local changes.

## Shared update contract

The intended update flow is:

1. Select an immutable Bootstrap source revision and validate its compatibility with the destination manifest.
2. Observe the destination at one resolved commit SHA.
3. Compare only explicitly bootstrap-managed paths and produce a deterministic plan.
4. Treat unchanged files as no-ops, clean managed files as eligible updates, missing managed files as eligible additions, and local drift as a blocking conflict.
5. Apply only the reviewed plan on a destination branch and open a pull request.
6. Let the destination's own required checks and maintainers decide whether to merge.
7. Read back the exact resulting head and verify expected content digests before reporting success.

No update writes directly to the destination default branch, bypasses branch protection, force-pushes, resolves conflicts by discarding user changes, or merges automatically. If safe PR creation or exact-head verification is unavailable, the operation must stop with a deterministic plan and actionable diagnostics.

Current implementation status is deliberately narrower than the target contract: `observe`, `audit`, and `plan` are read-only; local `apply` creates only missing managed files and never overwrites existing content. The remote PR-oriented update capability is tracked in [#107](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/107); it must not be described as available until merged and tested.

## Compatibility and migration

- Manifest schema v2 is the current destination contract. Schema v1 is accepted only as migration input through the explicit v1-to-v2 migration.
- The component compatibility matrix must agree with the manifest's schema version and Gateway protocol/task contracts. CI rejects inconsistent declarations.
- Shared update inputs resolve to immutable commits before reading source files. A branch name may help discover a candidate but is not an immutable execution input.
- Unknown future manifest versions and unsupported component combinations fail closed before mutation.
- Bootstrap and Gateway have independent version lifecycles; their versions are not assumed to move together.

## Security and governance

- Preserve existing protections and require the destination's own PR gate.
- Use least-privilege GitHub permissions and validate destination identity, actor authorization, source revision, target SHA, and PR linkage.
- Keep secrets in the destination's own protected settings; never copy credentials into template files or task payloads.
- Gateway initialization is optional orchestration, not a requirement for normal repository operation.
- No direct default-branch writes, force pushes, ruleset bypasses, approval inflation, or weakening of tests.

## Verification strategy

Use the existing standard-library test suite and PR gate. Keep conformance deliberately small and representative:

1. Clean/minimal destination.
2. Customized destination with stronger governance and repository-owned files.
3. Destination with local changes to a bootstrap-managed file.

Tests must prove ownership preservation, deterministic planning, conflict behavior, idempotency, and exact-head checks where applicable. Live multi-repository support claims require actual owner-authorized destination evidence; fixtures alone do not prove live adoption.

## Explicit non-goals

- Central fleet inventory, dashboard, or continuous drift polling.
- A hosted control plane, database, queue, or mandatory paid service.
- Automatic updates pushed to every adopter.
- Forced uniform versions or silent synchronization.
- Generic rollback of application code or repository-owned settings.
- Arbitrary conflict resolution or destructive "reset to template" behavior.
- A broad test fleet or speculative compatibility matrix for every conceivable repository.

## Consequences

The design stays understandable and GitHub-native. The cost is that adopters choose when to review and merge shared updates, and conflicts require human judgment. That is intentional: independent ownership is more valuable than unattended uniformity.

## Supersession

This document supersedes the former [Repository Engineering Lifecycle Manager architecture](repository-engineering-lifecycle.md), whose E1–E8 scope was broader than the product need. The old path remains as a short historical pointer; active requirements are maintained in [#19](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/19), [#107](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/107), and [#108](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/108).
