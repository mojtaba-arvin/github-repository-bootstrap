# Agent Skills Architecture Redesign

- **Status:** Accepted and implemented target architecture; implementation is tracked by #138–#144 and the redesign PR.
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

The audit retains the small, independently useful engineering standards/evidence contracts as Skills, narrows GitHub routing to non-routine route decisions, and moves deep task detail into package-local references. It distinguishes a shared precondition from a task workflow and assigns one canonical owner to each rule.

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

## Implemented target architecture

### Canonical source and host adapters

- Canonical public packages live in .agents/skills/<skill-id>/, with one SKILL.md per package and optional package-local references/, assets/, and templates.
- .agents/skills/ is the native Codex project discovery path and is supported by documented Copilot surfaces. Claude Code and Copilot VS Code have different native project paths; see Agent Skill Host Compatibility.
- The repository does not copy every Skill into every possible host path by default. Host-specific installation is explicit; duplicate discovery is avoided.
- The template updater treats the canonical package library as Bootstrap-managed content and carries updates through a reviewed consumer PR. The exact Bootstrap source SHA and manifest file digests remain the version/integrity contract.
- Optional gh skill installation is documented as a public-preview convenience, not a runtime or update dependency.

### Responsibility taxonomy

- Task Skills: focused workflows with clear triggers, inputs, outputs, authority, and verification.
- Shared contracts: GitHub route selection, engineering standards, and engineering evidence remain independently loadable Skills because each has a distinct conditional trigger. They are not a universal preamble.
- Repository guidance: AGENTS.md carries only minimal always-applicable discovery and GitHub routing invariants. Routine supported GitHub collaboration does not require loading the full routing Skill.
- References: deep decision models, domain architecture, onboarding patterns, diagnostics, optimization procedures, and baseline profiles are loaded only when relevant.
- Deterministic validation: schema, package structure, catalog integrity, reference links, and managed digests are checked by repository tests; model-based selection is not represented as a deterministic test.

### Skill dispositions

| Previous Skill | Disposition | Result |
|---|---|---|
| github-operation-routing | Retain and narrow | Conditional route-selection Skill; minimal routing remains in AGENTS.md |
| engineering-standards | Retain | Shared engineering contract |
| engineering-evidence | Retain | Shared verification/evidence contract |
| issue-creation-decision | Retain and restructure | Concise workflow with decision, authoring, and reconciliation references |
| dataset-readiness | Retain | Focused dataset fitness assessment |
| data-enablement | Retain and restructure | End-to-end workflow; architecture, onboarding, and domain details disclosed on demand |
| cli-data-efficiency | Retain | Focused remote-data and terminal rendering workflow |
| prebuilt-image-external-acceptance | Retain and restructure | Core acceptance workflow; incident diagnostics and optimization are on-demand references |
| actions-policy-blocker-remediation | Retain | Narrow event-policy startup blocker workflow |
| commit-message-audit | Retain and restructure | Target-specific audit/enforcement; baseline and CI details moved to references |
| branch-policy-implementation | Retain | Target-specific branch-policy retrofit workflow |
| repository-governance-repair | Merge | Governance repair mode under repository-engineering-governance |
| apply-engineering-standards | Merge | Baseline adoption mode under repository-engineering-governance |

The resulting catalog has 12 independently invocable Skills. The two repository-wide audit/repair entry points now share one Skill and choose a mode; their detailed workflows remain separate references so the relevant path can be loaded without loading the other.

### Composition and precedence

1. Target-local governance, law, security, privacy, and authorization remain authoritative.
2. Repository guidance applies always; a task Skill activates only when its trigger matches.
3. The domain Skill owns task execution. Shared contracts contribute only the relevant cross-cutting requirement.
4. A Skill loads only the references needed for the current phase or failure condition.
5. Consumer extensions add local context and may narrow scope; they cannot weaken canonical invariants or stronger target-local controls.
6. If two Skills appear to own the same action, prefer the explicit domain owner and load the shared contract only for its distinct concern. Do not duplicate execution or Issue creation.

### Versioning

Keep one atomic Bootstrap snapshot. The current Skills form a small compatible library with shared cross-links, a shared catalog, and manifest integrity. Independent per-Skill releases would require dependency compatibility, mixed-version tests, and a more complex consumer update contract without a demonstrated benefit. Reconsider only when independent release cadence becomes a real consumer need.

## Research and host evidence

The open Agent Skills format defines the package, not one universal project discovery directory. Current official documentation identifies host-specific locations and surface differences. The compatibility matrix and links are maintained in Agent Skill Host Compatibility. Re-check those documents before changing the supported host matrix.

Key sources:
- Open Agent Skills specification: https://agentskills.io/specification
- OpenAI Codex Build Skills: https://learn.chatgpt.com/docs/build-skills
- VS Code Agent Skills reference: https://code.visualstudio.com/docs/agents/reference/agent-skills-reference
- GitHub Copilot Agent Skills: https://docs.github.com/en/copilot/concepts/customizations/agent-skills
- GitHub Copilot gh skill install/update: https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills
- Claude Agent Skills overview: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Anthropic Agent Skills guide: https://resources.anthropic.com/hubfs/The-Complete-Guide-to-Building-Skill-for-Claude.pdf

## Safety and execution constraints

- No force push, direct protected-branch write, governance bypass, or weakening of tests/checks.
- No relaxation of security, privacy, authorization, provenance, licensing, or evidence requirements.
- No claim that a host supports a feature unless supported by current official documentation or a reproducible test.
- Changes remain in Bootstrap and are reviewed through its normal PR and CI governance.
- Since there are no consumers, avoid building compatibility shims for hypothetical legacy consumers. Keep only migration machinery justified by a real format or snapshot requirement.
