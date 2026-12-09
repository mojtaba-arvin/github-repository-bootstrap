# Public Agent Skills

This catalog is the discovery index for the portable, reusable Skills maintained by GitHub Repository Bootstrap. Each Skill has one canonical implementation and explicit invocation conditions.

## Shared engineering Skills

| Skill | Load it when | Do not load it merely because |
|---|---|---|
| [GitHub Operation Routing](github-operation-routing/SKILL.md) | Before each GitHub read, write, workflow dispatch, or repository operation; classify the action and select an authorized route. | A task is unrelated to GitHub. |
| [Engineering Standards](engineering-standards/SKILL.md) | Defining or evaluating engineering requirements, Issues, PRs, architecture, provenance, security, or licensing. | Performing a routine implementation step with no standards decision. |
| [Engineering Evidence](engineering-evidence/SKILL.md) | Planning acceptance, verifying completion, making test/release claims, or assembling requirement-to-release traceability. | Every trivial edit or exploratory read. |

## Discovery and invocation contract

- Begin discovery here; do not rely on agent memory, prior conversations, private prompts, or undocumented external references.
- `AGENTS.md` provides the stable entry point and tells agents when to load each Skill.
- Load only the Skill(s) relevant to the current action. A specialist can reference a shared Skill by this repository-relative path; it must not duplicate the Skill's content.
- Routing is an action precondition for GitHub operations. Standards and Evidence are conditional engineering contracts, not mandatory steps in every task.
- The catalog is an index, not an instruction to execute every listed Skill on every invocation.
- Target-local governance and stronger controls always remain authoritative.

## Versioning and compatibility

- The three Skills are versioned as one Bootstrap snapshot, not as independently floating documents.
- A consumer selects an exact snapshot by pinning a full lowercase 40-character Bootstrap commit SHA. The same SHA identifies the catalog and all three Skill files.
- `bootstrap-manifest.json` records a SHA-256 digest for every managed Skill file. After a successful update, `applied_state.source_repository`, `applied_state.source_commit`, and `applied_state.destination_base_sha` record the exact selected source snapshot and destination base; the same PR updates those fields and the per-file digests together.
- Do not use a floating `main` URL as a production version pin. A newer snapshot is adopted only through an explicit template-update request and a reviewed destination PR.
- Independent per-Skill semantic versions are intentionally not introduced: they would allow a mixed set of contracts without a demonstrated compatibility need. If independent release cadence becomes necessary, introduce a compatibility contract and migration policy first.

## Ownership

- This repository owns canonical Skill content, public version history, compatibility, validation, manifest digests, and maintenance.
- Consumers may add target-specific instructions but must not silently fork or weaken the shared contract.
- The GitHub Agent Gateway repository owns Gateway-specific implementation, capability registration, and its own canonical Gateway Skill. This catalog links to that source rather than duplicating it.

## Maintenance

- Keep each Skill listed exactly once and keep one canonical implementation per Skill.
- Every Skill must state its mission, authority/boundaries, workflow or execution rules, and acceptance evidence.
- Validate catalog entries and managed-file digests in CI.
- Update consumer references when canonical paths change; do not retain duplicate implementations as aliases.
