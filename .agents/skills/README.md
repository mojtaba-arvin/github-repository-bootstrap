# Public Agent Skills

This catalog is the discovery index for portable, reusable Skills maintained by GitHub Repository Bootstrap. Each entry has one canonical implementation, a category, an explicit trigger, and a non-trigger boundary. The catalog is an index, not a request to execute every Skill.

## Shared engineering contracts

| Skill | Load it when | Do not load it merely because |
|---|---|---|
| [GitHub Operation Routing](github-operation-routing/SKILL.md) | Before each GitHub read, write, workflow dispatch, or repository operation; classify that action and select an authorized route. | A task is unrelated to GitHub. |
| [Engineering Standards](engineering-standards/SKILL.md) | Defining or evaluating engineering requirements, Issues, PRs, architecture, provenance, security, or licensing. | Performing a routine implementation step with no standards decision. |
| [Engineering Evidence](engineering-evidence/SKILL.md) | Planning acceptance, verifying completion, making test/release claims, or assembling requirement-to-release traceability. | Every trivial edit or exploratory read. |

## Backlog & Issue Management

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Issue Creation Decision](issue-creation-decision/SKILL.md) | Deciding whether work warrants an Issue, or creating/splitting/retaining/closing/deferring backlog items. | Routine Issue collaboration or implementation with no backlog decision. |

## Data Quality, Architecture & Product Enablement

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Dataset Readiness](dataset-readiness/SKILL.md) | Assessing a named dataset's suitability, quality, provenance, rights, representativeness, or operational readiness for a stated purpose. | Product ingestion architecture or dataset discovery alone. |
| [Data Enablement](data-enablement/SKILL.md) | Designing or implementing user/organization-owned data intake, qualification, provenance, lifecycle, privacy, evaluation, or self-hosted onboarding. | Dataset sourcing alone or a one-off readiness assessment. |

## Developer Tooling & Data Access

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [CLI Data Efficiency](cli-data-efficiency/SKILL.md) | CLI/API dashboards, paginated remote data, refresh/caching, GraphQL/REST loading, or terminal table rendering. | General backend performance or non-data CLI tasks. |

## Build, Packaging & External Acceptance

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Prebuilt Image External Acceptance](prebuilt-image-external-acceptance/SKILL.md) | A self-contained Docker/OCI deliverable must run on another host, or CI cannot prove a required external-host claim. | Ordinary Dockerfile work or CI-only container tests. |

## GitHub Actions & CI Governance

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Actions Policy Blocker Remediation](actions-policy-blocker-remediation/SKILL.md) | A reproducible Actions run is rejected before job execution by an event policy. | Test failures, workflow bugs, runner outages, missing secrets, or quota exhaustion. |

## Git & Change Governance

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Commit Message Audit](commit-message-audit/SKILL.md) | Auditing commit subjects/PR titles or implementing target-adapted enforcement. | Writing a single commit message or rewriting merged history. |
| [Branch Policy Implementation](branch-policy-implementation/SKILL.md) | A target's branch naming policy is missing, contradictory, or explicitly needs a retrofit. | Routine branch creation or replacing coherent local controls. |

## Repository Governance & Engineering Quality

| Skill | Trigger | Do not invoke for |
|---|---|---|
| [Repository Governance Repair](repository-governance-repair/SKILL.md) | Existing repository governance, protection, contribution, or agent-operability controls need repair. | New-repository initialization or ordinary feature work. |
| [Apply Engineering Standards](apply-engineering-standards/SKILL.md) | A target needs an engineering-baseline assessment or a concrete standards gap repaired. | Every routine code change or replacing stronger local policy. |

## Discovery and invocation contract

- Begin discovery here; do not rely on agent memory, prior conversations, private prompts, or undocumented external references.
- Load only the Skill(s) whose trigger matches the current task. The catalog categories help discovery; they do not imply execution.
- Routing is an action precondition for GitHub operations. Standards and Evidence are conditional engineering contracts, not mandatory steps in every task.
- A Skill can be independently invoked. A parent orchestrator may delegate it only when its trigger and evidence justify that specialist.
- Before applying a Skill to a consumer repository, check for the matching agent-customizations/skills/<skill-id>.md extension described in [the customization contract](../../../docs/architecture/skill-customization.md).
- Target-local governance and stronger controls remain authoritative.

## Versioning and compatibility

- All Bootstrap-managed Skills, the catalog, and their companion templates are versioned as one immutable Bootstrap snapshot, not as independently floating documents.
- A consumer selects an exact snapshot by pinning a full lowercase 40-character Bootstrap commit SHA. Use the same SHA for the catalog, all selected Skill files, and companion assets.
- bootstrap-manifest.json records a SHA-256 digest for every Bootstrap-managed file. A successful consumer update records applied_state.source_repository, applied_state.source_commit, and applied_state.destination_base_sha with the managed-file digests in the same reviewed PR.
- Do not use a floating main URL as a production version pin. A newer snapshot is adopted only through an explicit template-update request and a reviewed destination PR.
- Independent per-Skill semantic versions are intentionally not introduced: all Skills form one compatible Bootstrap snapshot. Add independent release cadence only with an explicit compatibility and migration contract.

## Ownership and customization

- Bootstrap owns canonical Skill content, public version history, compatibility, validation, manifest digests, and maintenance.
- Consumer repositories do not edit or fork Bootstrap-managed Skill files. Their updates are proposed through the normal template-update PR.
- A consumer-specific extension lives at agent-customizations/skills/<skill-id>.md. It is repository-owned, additive, and excluded from Bootstrap-managed paths; template updates therefore preserve it.
- Extensions may add local context, narrow scope, specify local commands/paths, or add acceptance criteria. They may not weaken canonical safety, security, privacy, authorization, evidence, or target-local governance. Conflicts preserve the stronger rule and must be surfaced.
- To improve the reusable Skill for every consumer, change it in Bootstrap. To specialize one consumer, change only that consumer's extension file. This is composition/decorator-style extension, not editing or subclassing the managed source.
- The Gateway repository owns Gateway implementation, capability registration, and its canonical Gateway Skill. This catalog links to that source rather than duplicating it.

## Maintenance

- Keep each Skill listed exactly once and keep one canonical implementation per Skill.
- Every Skill must state its trigger, non-trigger conditions, authority/boundaries, workflow, acceptance evidence, and failure/owner-action boundaries.
- Validate catalog entries, customization hooks, and managed-file digests in CI.
- Update consumer references when canonical paths change; do not retain duplicate implementations as aliases.
