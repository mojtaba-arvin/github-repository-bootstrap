# Repository-owned Agent Skill Customizations

This directory is the consumer-owned extension layer for Bootstrap-managed Agent Skills.

- Keep canonical Skill files under skills/<skill-id>/SKILL.md unchanged; they are Bootstrap-managed and updated through reviewed template-update PRs.
- Add only the target-specific extension you need at agent-customizations/skills/<skill-id>.md.
- Extensions are additive: product context, local paths/commands, narrower scope, and extra acceptance criteria are appropriate. Weakening canonical safety, security, privacy, authorization, evidence, or stronger repository governance is not.
- Files in this directory are repository-owned and are intentionally excluded from Bootstrap-managed paths, so a Bootstrap update preserves them.
- To change the shared procedure for all adopters, propose a change to GitHub Repository Bootstrap. Do not fork the managed Skill in this repository.

See [the customization contract](../docs/architecture/skill-customization.md).
