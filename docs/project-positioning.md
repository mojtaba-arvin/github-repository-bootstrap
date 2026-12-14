# Project Positioning and Repository Metadata

This document records the evidence-based product description and public discovery metadata for GitHub Repository Bootstrap. It is intended to keep the README, GitHub repository About section, talks, and release descriptions consistent.

## One-sentence description

GitHub Repository Bootstrap is a GitHub-native foundation for creating and adopting repositories, safely evolving shared engineering standards, and coordinating recoverable agent work through repository-owned state and a single canonical workflow writer.

## The problem

A repository template is effective at project creation, but it does not by itself solve the ongoing maintenance of shared engineering practices.

Teams and individual maintainers commonly face three related problems:

1. Repeating the same baseline setup across repositories creates maintenance drift.
2. Blindly synchronizing template files can overwrite destination-specific work or governance.
3. Moving all lifecycle decisions into a central service can create operational coupling and a new control-plane dependency.
4. Agent work is fragile across crashes, lost context, and concurrent runs; external managers and state stores solve this by taking repository ownership away from the destination.

Bootstrap addresses shared-baseline maintenance and agent-work recovery while preserving destination ownership and autonomy.

## What the project provides

### Initialize new repositories

A new repository can be created from the GitHub template and then initialized through a destination-owned workflow. Initialization is proposed as a pull request and requires destination-side review. GitHub template creation does not copy repository settings, secrets, permissions, or Actions configuration; those remain explicit destination setup and verification tasks.

### Adopt existing repositories

An existing project does not need to be recreated. Adoption observes a bounded set of relevant paths at an exact destination commit, produces a read-only plan, classifies ownership, and proposes compatible Bootstrap capabilities and a destination manifest through a reviewable pull request. Project-specific files are preserved; ambiguous collisions fail closed.

### Update shared capabilities

Adopters can select an immutable Bootstrap source commit. The updater compares only explicitly `bootstrap-managed` paths, uses recorded content digests to detect local drift, and creates a destination pull request for eligible changes. It does not silently synchronize every repository, delete removed files, overwrite local edits, write directly to the default branch, or merge/enable Auto-merge as part of Apply. After exact PR read-back, the invoking agent may enable Auto-merge separately when all destination-required gates remain enforced.

## Core engineering ideas

- **Ownership-aware updates:** `bootstrap-managed`, `repository-owned`, `owner-managed`, and `externally-managed` paths have distinct authority boundaries.
- **Immutable provenance:** source revisions and destination base commits are pinned so a plan has a reproducible input state.
- **Digest-based drift detection:** existing content is compared with recorded and expected digests; unexpected local changes become conflicts.
- **Preview/apply separation:** planning is read-only; apply is bound to the exact destination base, plan digest, and idempotency key.
- **Concurrency and retry safety:** stale destination state is rejected; retries reuse only matching work rather than overwriting divergent branches.
- **Pull-request governance:** destination CI and maintainers retain final acceptance and merge authority.
- **Read-back verification:** the resulting PR head, changed paths, file modes, and content digests are checked before completion is claimed.
- **Decoupled components:** Bootstrap owns its public baseline and update contract; Gateway can provide authorized orchestration; the destination owns its application, settings, credentials, and final decisions.
- **Repository-native recovery:** one dedicated open Issue stores the compact Pending Work index; one destination-owned event workflow is its canonical writer; agents read and resume rather than publish state.
- **Serialized writer and atomic claims:** GitHub Actions concurrency control serializes snapshot publication; deterministic Issue refs use GitHub's atomic create-ref operation to converge concurrent claims.
- **Rebuild, do not replay:** each refresh reconstructs the snapshot from current GitHub Issues, PRs, and branches. Partial coverage is explicit and never interpreted as proof of absence.
- **Fail-closed relationships:** ambiguous or unknown links between Issues, branches, and PRs require inspection; stale/orphaned work is not automatically deleted or overwritten.

## Intended audience

- Senior and Staff engineers maintaining multiple repositories.
- Tech leads responsible for consistent engineering practices across projects.
- Platform and developer-experience engineers building lightweight, GitHub-native paved roads.
- Teams introducing repository-aware AI coding agents and reusable Agent Skills under explicit governance.

The project is especially relevant when maintainers want reusable standards but cannot accept destructive template synchronization or mandatory centralized runtime infrastructure.

## Relationship to current engineering trends

Bootstrap has meaningful overlap with several established areas, but should not be described as a complete product in each category:

| Area | Relationship | Accurate claim |
|---|---|---|
| Platform Engineering | Provides reusable repository capabilities and a lightweight paved-road foundation. | A GitHub-native building block for platform engineering, not a complete Internal Developer Platform. |
| Golden Paths | Packages repeatable repository conventions, workflows, and engineering guidance. | Supports reusable, adaptable engineering paths without forcing every repository to be identical. |
| Developer Experience | Reduces repeated setup and makes shared practices discoverable and maintainable. | Improves repository onboarding and baseline maintenance. |
| GitOps / change governance | Uses versioned inputs, declarative ownership metadata, reviewable pull requests, and verification. | Applies Git-based change-control ideas to shared repository files; it is not a general infrastructure reconciler. |
| Agentic / AI-assisted engineering | Publishes discoverable Agent Skills and repository guidance with explicit triggers and authority boundaries, plus a repository-local recovery index for in-progress work. | Makes repository workflows more agent-operable and recoverable; it is not an autonomous agent runtime or general-purpose multi-agent scheduler. |

Use these connections to explain the engineering context, not as unsupported claims of category leadership or market adoption.

## What Bootstrap is not

- Not a repository fleet manager, inventory dashboard, or continuous drift-monitoring service.
- Not an external control plane, hosted state server, external queue, or central database for Pending Work. The writer queue is GitHub Actions concurrency; the state record is a GitHub Issue in the destination repository.
- Not a transactional event ledger or strongly consistent task database; the recovery index is eventually consistent and explicitly records incomplete coverage.
- Not a general-purpose repository lifecycle manager.
- Not a mechanism for forcing every adopter to the same version or automatically rolling out changes.
- Not a replacement for destination CI, branch protection, code review, or maintainer judgment.
- Not a complete Internal Developer Platform or autonomous AI-agent runtime.

## Recommended GitHub About metadata

### Description

Use this concise description in the repository About field:

> GitHub-native repository standards and agent work recovery: one repo-local state Issue, one canonical workflow writer, no external state plane.

### Website

Do not set a separate Website URL until the project has a dedicated documentation site or maintained demo. The README and architecture documents already provide the canonical project entry points; linking the repository back to itself adds little value.

### Topics

Recommended initial topics, ordered by relevance:

- `github-template`
- `repository-template`
- `platform-engineering`
- `developer-experience`
- `repository-governance`
- `engineering-standards`
- `github-actions`
- `automation`
- `agent-skills`
- `ai-agents`
- `agent-coordination`
- `agent-recovery`

Keep the topic set focused. Revisit it when the public feature set changes; do not add unrelated popular topics merely to chase search traffic.

## Public messaging

### Short

Repository-native engineering standards and recoverable agent work—without an external control plane.

### Medium

Create and adopt repositories, evolve shared engineering standards safely, and recover agent work from repository-owned state with one canonical writer, serialized refreshes, atomic claims, and fail-closed relationship checks.

### Technical differentiator

Unlike a file-copy template or external agent manager, Bootstrap preserves destination ownership. Its Pending Work index lives in one GitHub Issue, is rebuilt by one destination-owned workflow, and is read—not written—by agents. Serialized refreshes and atomic Git ref claims coordinate concurrent work; ambiguous or incomplete evidence fails closed. The snapshot is eventually consistent, not a transactional event log. The complete writer, refresh, claim, and recovery contract is documented in [Pending Work Recovery and Auto-merge Lifecycle](architecture/pending-work-recovery.md). Separately, versioned template updates use explicit ownership, immutable provenance, drift detection, preview/apply binding, and reviewed pull requests.

## Evidence required for stronger claims

Before claiming broad adoption, measurable productivity gains, production-grade compatibility across all agent hosts, or complete end-to-end Gateway operation, publish corresponding evidence. Tests establish deterministic behavior for covered cases; live adopter evidence requires authorized destination runs, reviewed pull requests, exact-head verification, and destination read-back.
