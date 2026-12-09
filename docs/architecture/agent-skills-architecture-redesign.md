# Agent Skills Architecture Redesign

- **Status:** Accepted direction; detailed target design is pending the linked audit and architecture comparison.
- **Decision date:** 2026-12-09
- **Tracking:** [#138](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/138), [#139](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/139), [#140](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/140), [#141](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/141), [#142](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/142), [#143](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/143), [#144](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/144)

## Context

Bootstrap has not yet been adopted by destination repositories. There are no deployed consumer Skill snapshots whose compatibility must constrain this redesign. The current 13-Skill set, catalog, shared-contract arrangement, file layout, and invocation model are therefore implementation choices—not compatibility commitments.

The previous content-efficiency pass reduced the existing Skill corpus by 8.62% while preserving behavior. That work addressed repetition and document size, but did not establish that the current responsibility boundaries, discovery model, or execution contracts are the best architecture.

The product goal is not a smaller collection of Markdown files. It is a portable capability system that a newly started agent can discover and use without private memory, unnecessary context loading, or repeated human clarification.

## Decision

**Redesign the Agent Skills system from first principles before first consumer adoption. Do not preserve the current Skill count or boundaries for compatibility.**

The redesign may merge, split, rewrite, retire, relocate, or replace existing Skills; move content between Skills, shared guidance, references, and deterministic tools; and revise discovery, invocation, packaging, versioning, and validation contracts.

The design must remain grounded in the open Agent Skills format and the actual documented behavior of supported agent hosts. It must not assume that one host's private orchestration behavior is portable to every other host.

## Architectural principles

1. **Progressive disclosure:** discovery metadata is concise and discriminative; task instructions load only after selection; detailed references, templates, and assets load only when needed.
2. **One coherent task capability per Skill:** a Skill exists to improve a repeatable task workflow or domain decision, not to collect adjacent documentation. Split or combine only when task boundaries and real invocation behavior justify it.
3. **Correct instruction surface:** always-applicable repository rules belong in repository guidance; reusable task workflows belong in Skills; shared policy contracts belong in a clearly defined reusable surface; detailed background belongs in references; deterministic operations belong in scripts/tools when they materially improve reliability.
4. **Actionable contracts:** each Skill states its trigger and non-trigger conditions, purpose, authority, required inputs, expected outputs, execution steps, verification, failure/recovery behavior, and owner-action boundary.
5. **Composability without hidden orchestration:** Skills can be independently invoked and can cooperate. Dependencies, precedence, conflicts, and shared preconditions must be explicit. A catalog category is not an instruction to execute every Skill in that category.
6. **Least context and least authority:** load only relevant instructions and request only the permissions required for the selected operation. No universal workflow should silently authorize unrelated actions.
7. **Target-local authority:** destination governance, security, privacy, authorization, licensing, and stronger controls remain authoritative. Bootstrap contracts cannot weaken them.
8. **Evidence-driven design:** use representative positive, negative, ambiguous, and multi-Skill scenarios to validate discovery and execution. Static format checks alone are insufficient.
9. **Portable core, explicit adapters:** distinguish the open Skill package contract from host-specific discovery locations, metadata extensions, invocation policies, and tool integrations.
10. **No speculative framework:** do not add skills, agents, dependency managers, registries, or orchestration layers without a demonstrated recurring need and a testable benefit.

## Candidate responsibility surfaces to evaluate

These are categories for the audit, not a pre-approved directory layout or a commitment that each must exist:

| Surface | Responsibility |
|---|---|
| Repository guidance | Small, always-applicable instructions and links to the discovery entry point |
| Discovery catalog / metadata | Find relevant capabilities using concise scope and trigger descriptions |
| Task Skills | Focused, repeatable workflows with explicit inputs, outputs, authority, and verification |
| Shared contracts | Reusable cross-cutting requirements loaded only when relevant, without making every task execute every contract |
| References and assets | Deep policy detail, domain knowledge, templates, examples, and large decision tables loaded on demand |
| Scripts and tools | Deterministic validation, transformations, and operations that are more reliable as executable code |
| Evaluation | Structural conformance and behavioral tests for discovery, execution, composition, and failure handling |

The audit must explicitly test whether current shared-contract Skills should remain Skills or move to another surface. It must also distinguish a shared precondition from a task workflow and avoid duplicating a canonical rule across multiple files.

## Required design work

1. Inventory all current Skills and their supporting files, catalog entries, AGENTS guidance, templates, manifest ownership/digests, and validators.
2. Map each Skill's true job, triggers, non-triggers, inputs/outputs, authority, side effects, dependencies, references, failure paths, and actual task examples.
3. Evaluate overlap and boundaries, especially across GitHub routing, engineering standards/evidence, issue lifecycle, repository governance, branch policy, commit policy, and Actions policy.
4. Compare alternative responsibility taxonomies and invocation models against the open standard and official host documentation.
5. Assign an explicit disposition to every existing Skill: retain, rewrite, merge, split, retire, convert to shared guidance/contract, convert to reference, or convert to executable tool.
6. Define discovery, composition, precedence, conflict handling, versioning, consumer extension, and update semantics.
7. Implement the approved structure and update catalog, AGENTS guidance, templates, manifest digests, and consumer contracts atomically.
8. Add structural and behavioral evaluation fixtures, including false-positive and false-negative discovery cases.
9. Verify the exact proposed commit with repository CI before merge.

## Research baseline

The following primary sources inform the design. Re-check them during implementation because host support and documentation can change.

- [Open Agent Skills specification](https://openagentskills.dev/docs/specification) — package structure, metadata, optional resources, and progressive disclosure.
- [OpenAI / ChatGPT Build Skills](https://learn.chatgpt.com/docs/build-skills) — supported Skill package shape, explicit and implicit invocation, description quality, scripts, references, and host-specific metadata.
- [OpenAI Codex Skill Creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) — focused scope, avoid generic advice, preserve task intent, and define stopping conditions.
- [Anthropic: Equipping agents with Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) and [Complete Guide to Building Skills](https://resources.anthropic.com/hubfs/The-Complete-Guide-to-Building-Skill-for-Claude.pdf) — evaluation-first development, progressive disclosure, composability, and splitting rarely co-used material.
- [GitHub Copilot: Adding agent skills](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills) — skill activation based on descriptions and distinction from always-applicable custom instructions.
- [VS Code Agent Skills](https://code.visualstudio.com/docs/agent-customization/agent-skills) — distinction between task-scoped Skills and always-applied or path-scoped instructions.

## Early audit observations

These findings are hypotheses to validate in the detailed inventory, not final architecture decisions:

- The source repository stores Skills under `skills/<name>/`, while the open format deliberately leaves installation/discovery locations to each host. Official VS Code documentation currently identifies distinct project locations for Copilot (`.github/skills/`), Claude (`.claude/skills/`), and Codex (`.agents/skills/`); it also documents an experimental Codex integration that can discover `.github/skills/`. Therefore, canonical source storage must not be confused with native consumer discovery. The consumer installation contract must be tested per supported host.
- `AGENTS.md` requires loading GitHub Operation Routing before every GitHub action, making it a universal GitHub-operation precondition rather than a fully conditional task Skill. Decide whether this is best expressed as compact durable guidance plus a narrowly scoped routing reference/Skill.
- `engineering-standards` and `engineering-evidence` are cross-cutting contracts, while `apply-engineering-standards` and several policy Skills contain overlapping quality, verification, and evidence rules. Establish one canonical owner for each rule and load it only at the relevant decision/execution stage.
- Several large Skills bundle multiple phases or specialist concerns. Their size alone is not proof they should split; co-invocation patterns and task boundaries must determine whether detail moves to references or becomes a separate capability.

Host discovery references:
- [VS Code Agent Skills reference](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference)
- [GitHub Copilot Skills](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills)
- [OpenAI Build Skills](https://learn.chatgpt.com/docs/build-skills)

The first-pass inventory and overlap analysis is recorded separately in [Initial Agent Skills Inventory and Architecture Audit](agent-skills-audit-initial-findings.md). It is deliberately provisional until the representative trigger/composition evaluation is complete.

## Explicit non-decisions

This ADR does not yet freeze:
- the final number or names of Skills;
- whether shared contracts remain Skills;
- the final directory tree or catalog format;
- whether any orchestration/custom-agent layer is needed;
- independent Skill versioning versus one atomic snapshot;
- the exact host-specific adapter set.

Those decisions require the inventory, official host-behavior comparison, and representative invocation evaluations tracked by Issues #139–#144.

## Safety and execution constraints

- No force push, direct protected-branch write, governance bypass, or weakening of tests/checks.
- No relaxation of security, privacy, authorization, provenance, licensing, or evidence requirements.
- No claim that a host supports a feature unless supported by current official documentation or a reproducible test.
- Changes remain in Bootstrap and are reviewed through its normal PR and CI governance.
- Since there are no consumers, avoid building compatibility shims for hypothetical legacy consumers. Keep only migration machinery justified by a real format or snapshot requirement.
