# Public Agent Skills

This catalog lists the portable, reusable Skills maintained by GitHub Repository Bootstrap. Each Skill is independently invocable and has one canonical implementation.

## Shared engineering Skills

- [GitHub Operation Routing](github-operation-routing/SKILL.md) — classifies each GitHub action and selects an authorized Integration, target-local Task-v1, or central Gateway route.
- [Engineering Standards](engineering-standards/SKILL.md) — defines proportionate, target-agnostic expectations for Issues, PRs, architecture, provenance, security, and licensing.
- [Engineering Evidence](engineering-evidence/SKILL.md) — maintains traceability from requirement through Issue, PR, commit, tests, CI, decisions, and release evidence.

## Ownership and use

- This repository owns the canonical content, public version history, compatibility, validation, and maintenance of these Skills.
- Consumers should reference the canonical paths in this repository rather than maintain independent copies.
- A consumer may add target-specific instructions, but must not silently fork or weaken the shared contract.
- Target-local governance and stronger controls always remain authoritative.
- The GitHub Agent Gateway repository owns Gateway-specific implementation, capability registration, and its own canonical Gateway Skill. The routing Skill links to that source rather than duplicating it.

## Maintenance

- Keep each Skill listed exactly once.
- Keep one canonical implementation per Skill.
- Every Skill must state its mission, authority/boundaries, workflow or execution rules, and acceptance evidence.
- Validate catalog entries and managed-file digests in CI.
- Update consumer references when canonical paths change; do not retain duplicate implementations as aliases.
