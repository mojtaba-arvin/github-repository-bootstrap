# Project Positioning and Repository Metadata

This document records the evidence-based product description and public discovery metadata for GitHub Repository Bootstrap. It is intended to keep the README, GitHub repository About section, talks, and release descriptions consistent.

## One-sentence description

GitHub Repository Bootstrap is a GitHub-native foundation for creating repositories, adopting existing projects, and safely evolving shared engineering practices through versioned, ownership-aware updates.

## The problem

A repository template is effective at project creation, but it does not by itself solve the ongoing maintenance of shared engineering practices.

Teams and individual maintainers commonly face three related problems:

1. Repeating the same baseline setup across repositories creates maintenance drift.
2. Blindly synchronizing template files can overwrite destination-specific work or governance.
3. Moving all lifecycle decisions into a central service can create operational coupling and a new control-plane dependency.

Bootstrap addresses the shared-baseline lifecycle while preserving destination ownership and autonomy.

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
| Agentic / AI-assisted engineering | Publishes discoverable Agent Skills and repository guidance with explicit triggers and authority boundaries. | Makes repository workflows more agent-operable; it is not an autonomous agent platform. |

Use these connections to explain the engineering context, not as unsupported claims of category leadership or market adoption.

## What Bootstrap is not

- Not a repository fleet manager, inventory dashboard, or continuous drift-monitoring service.
- Not a hosted control plane, central database, queue, or mandatory paid service.
- Not a general-purpose repository lifecycle manager.
- Not a mechanism for forcing every adopter to the same version or automatically rolling out changes.
- Not a replacement for destination CI, branch protection, code review, or maintainer judgment.
- Not a complete Internal Developer Platform or autonomous AI-agent runtime.

## Recommended GitHub About metadata

### Description

Use this concise description in the repository About field:

> GitHub-native foundation to create, adopt, and safely evolve repositories with versioned, ownership-aware engineering standards.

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

Keep the topic set focused. Revisit it when the public feature set changes; do not add unrelated popular topics merely to chase search traffic.

## Public messaging

### Short

Reusable engineering foundations for independent GitHub repositories.

### Medium

Create new repositories, adopt existing projects, and evolve shared engineering standards through immutable versions, explicit ownership, conflict-aware planning, and reviewed pull requests.

### Technical differentiator

Unlike a file-copy template, Bootstrap models ownership and provenance. It detects local drift, separates read-only planning from apply, binds execution to a pinned source and destination state, and verifies the resulting pull request without taking ownership of the destination project.

## Evidence required for stronger claims

Before claiming broad adoption, measurable productivity gains, production-grade compatibility across all agent hosts, or complete end-to-end Gateway operation, publish corresponding evidence. Tests establish deterministic behavior for covered cases; live adopter evidence requires authorized destination runs, reviewed pull requests, exact-head verification, and destination read-back.
