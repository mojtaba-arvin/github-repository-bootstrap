# Initial Agent Skills Inventory and Architecture Audit

- **Status:** Initial static audit; dispositions are hypotheses pending task-level and host-level evaluation.
- **Date:** 2026-12-09
- **Tracking:** [#138](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/138), [#139](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/139), [#140](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/140)
- **Baseline:** `main` at `4b063003b460682e429d4abc12ea51a12eec3c3a`

## 1. Inventory baseline

The 13 current `SKILL.md` files contain 219,722 characters across 2,555 lines. This is the post-efficiency-refactor baseline, not a recommended target size.

| Skill | Characters | Lines | Primary responsibility (current) | Initial architecture hypothesis |
|---|---:|---:|---|---|
| github-operation-routing | 9,739 | 112 | Select authorized GitHub route per action | Likely a cross-cutting execution contract or host adapter, not necessarily a task Skill; retain detailed route decision tree on demand |
| engineering-standards | 4,439 | 77 | Define/review engineering quality expectations | Likely shared contract/reference; evaluate whether it needs implicit Skill activation |
| engineering-evidence | 2,831 | 46 | Trace requirements to implementation and evidence | Likely shared verification contract/reference; assess duplication with each workflow's acceptance section |
| issue-creation-decision | 40,850 | 476 | Create/split/retain/close/defer backlog items | Keep a focused backlog decision workflow, but move lifecycle policy and long examples to canonical policy/reference; review repeated capability and routing gates |
| dataset-readiness | 3,910 | 63 | Assess named dataset fitness for a purpose | Strong candidate to retain as a focused task Skill |
| data-enablement | 33,602 | 435 | Design and implement user-owned data capability | Retain only if one coherent end-to-end product workflow; move domain patterns, templates, and deep architecture detail to references; evaluate phase boundaries |
| cli-data-efficiency | 10,972 | 132 | Optimize bounded remote data loading and CLI rendering | Strong candidate to retain as a focused implementation Skill; review whether worked history belongs in a reference |
| prebuilt-image-external-acceptance | 39,416 | 402 | Design, publish, and externally accept OCI deliverables | Core workflow may be coherent; move registry diagnostics and transfer optimization to on-demand references unless independently recurring task triggers are demonstrated |
| actions-policy-blocker-remediation | 14,063 | 144 | Remediate proven Actions event-policy startup blockers | Candidate focused specialist Skill; verify whether the narrow trigger is frequent and distinct enough to justify a standalone entry |
| commit-message-audit | 25,103 | 261 | Audit/remediate/enforce commit and PR-title policy | Candidate task Skill; assess audit vs policy implementation vs historical cleanup as one workflow or separate tasks |
| branch-policy-implementation | 17,562 | 198 | Audit and implement target branch naming policy | Candidate task Skill; compare its repository-wide rollout lifecycle with commit-message-audit |
| repository-governance-repair | 6,165 | 65 | Audit/repair governance and agent operability | High overlap risk with apply-engineering-standards; test whether this is a distinct governance-only task or an unnecessary parallel entry point |
| apply-engineering-standards | 11,070 | 144 | Assess/adopt engineering baseline in existing repo | Candidate main baseline-adoption workflow; define precise boundary with repository-governance-repair and shared standards contract |

## 2. Cross-cutting findings

### 2.1 Discovery path is not the same as source path

The initial audit baseline used skills/<name>/SKILL.md; the implemented canonical source now lives under .agents/skills/<name>/SKILL.md. The open Agent Skills format defines the package structure but does not define a universal project discovery directory. Current official documentation describes host- and surface-specific locations: Codex uses .agents/skills; Claude Code uses .claude/skills; Copilot in VS Code uses .github/skills; other Copilot surfaces document support for .github/skills, .claude/skills, and .agents/skills. VS Code's experimental Codex integration also discovers .github/skills. See the maintained host matrix in agent-skill-host-compatibility.md.

**Finding:** an `AGENTS.md` link to `skills/README.md` is useful repository guidance, but must not be treated as proof that a host natively discovers every Skill. The architecture must explicitly separate canonical source/catalog storage from consumer installation/discovery. Test supported host versions and locations before choosing generated copies, symlinks, installer output, or a single canonical path.

Official references:
- https://agentskills.io/specification
- https://code.visualstudio.com/docs/agents/reference/agent-skills-reference
- https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills
- https://learn.chatgpt.com/docs/build-skills

### 2.2 Universal routing load vs conditional Skill activation

`AGENTS.md` currently requires agents to load `github-operation-routing` before every GitHub read, write, workflow dispatch, or repository operation. The catalog likewise describes it as a precondition for every GitHub action.

This creates a deliberate universal activation path for one Skill, even though the catalog otherwise promises conditional Skill loading. The routing invariants are important, but the full 9,739-character procedure may not need to be loaded for every routine read or comment.

**Hypothesis:** keep the minimum safe routing invariant in always-on repository guidance; move the detailed route/capability decision tree to an on-demand contract or Skill that is loaded when the operation is privileged, ambiguous, unsupported by the direct integration, or requires Gateway/Task-v1 selection. Verify that this does not create an unsafe direct-operation fallback.

### 2.3 Shared contracts and duplicated workflow checks

- `engineering-standards` defines issue, PR, architecture, provenance, security, and licensing expectations.
- `engineering-evidence` defines traceability and evidence rules.
- `apply-engineering-standards` installs/adapts a target baseline.
- Several specialist Skills restate routing, exact-head verification, acceptance, and reporting requirements.

These responsibilities are not necessarily duplicates: a standard defines what must be true; a specialist workflow performs a task; evidence rules govern what may be claimed. However, the current architecture has three shared Skills and many local checklists without a formal rule-ownership map.

**Hypothesis:** define a single canonical owner for each cross-cutting invariant and reference it at the decision point where it applies. Avoid loading all shared contracts as a universal preamble.

### 2.4 Governance repair vs baseline adoption

`repository-governance-repair` repairs protection, contribution, permissions, and agent-operability controls. `apply-engineering-standards` performs a broader engineering-baseline assessment and adoption, including target-specific gap mapping and implementation.

The distinction may be legitimate, but both are repository-wide audit-and-repair entry points. Define mutually exclusive triggers, inputs, outputs, and completion boundaries—or merge them into one workflow with an explicit mode only if real tasks show that is simpler.

### 2.5 Long Skills bundle procedures and references

- `issue-creation-decision` overlaps the repository's existing Engineering Baseline Issue Lifecycle policy and contains a substantial agent-capability preflight, lifecycle taxonomy, dependency/critical-path logic, issue authoring, and reconciliation procedure. Keep policy canonical in one place; the Skill should orchestrate its application.
- `data-enablement` contains architecture, qualification, privacy, provenance, evaluation, issue decomposition, implementation, new-repository onboarding, domain patterns, and operational completion. Test whether these phases form one end-to-end capability or a family of independently invoked tasks. Move templates and detailed domain patterns out of the main instructions.
- `prebuilt-image-external-acceptance` combines image design, publication, host launcher, external acceptance, registry blob diagnostics, and transfer-size optimization. Keep the end-to-end acceptance gate coherent if it is one task; make incident-specific diagnostics and optimization on-demand references unless independent activation is proven.

Length is a signal to inspect, not a rule to split. Splitting by phase alone can create unnecessary discovery burden and force agents to load several Skills for one task.

## 3. Other structural risks to evaluate

1. **Catalog/AGENTS duplication:** both define discovery and shared Skill invocation. Keep one canonical catalog; keep always-on guidance minimal and link to it.
2. **Repeated customization footer:** all 13 Skills include a consumer customization hook to the same contract. Evaluate whether this is required for portable invocation or whether a loader/catalog contract can express it once without making consumer extensions undiscoverable.
3. **Atomic snapshot versioning:** one full Bootstrap SHA and manifest digest set simplify compatibility, but every Skill update potentially couples all capabilities into one consumer adoption unit. Compare this with per-Skill package versions or compatibility groups before deciding; do not introduce independent versioning without a real dependency contract.
4. **Host metadata:** current Skills have only `name` and `description`. Evaluate optional host-specific metadata (for example `agents/openai.yaml`) without making host-specific fields part of the portable core.
5. **Executable vs instructional logic:** identify deterministic validation, parsing, inventory, and transformation steps that belong in scripts; keep judgment, authorization, and context-sensitive decisions in instructions.
6. **Behavioral evaluation:** current tests validate catalog entries, required headings, customization links, and manifest digests. They do not measure whether an agent selects the right Skill, avoids false activation, composes Skills correctly, or completes a workflow.

## 4. Preliminary disposition queue

These are audit priorities, not final approvals:

| Priority | Candidate | Next decision |
|---|---|---|
| P0 | Skill discovery and consumer install paths | Establish actual native paths and supported harness matrix |
| P0 | Routing as always-on contract vs Skill | Preserve safety while minimizing universal context load |
| P0 | Governance repair vs engineering baseline adoption | Merge or define non-overlapping triggers |
| P1 | Engineering standards/evidence surfaces | Decide contract/reference/Skill status and canonical rule ownership |
| P1 | Issue creation decision | Reconcile with canonical Issue Lifecycle policy and reduce procedural duplication |
| P1 | Data enablement | Validate end-to-end task coherence and extract references |
| P1 | Prebuilt image external acceptance | Separate core acceptance from incident/optimization references |
| P2 | Catalog and customization duplication | Simplify without losing discoverability or consumer extension behavior |
| P2 | Snapshot versioning | Compare atomic snapshot with independently versioned capabilities |
| P2 | Evaluation | Add positive, negative, ambiguous, and composition fixtures |

## 5. Evaluation required before final disposition

For each Skill, prepare representative prompts in four classes:

1. **Positive:** a clear request that must activate this capability.
2. **Negative:** a nearby request that must not activate it.
3. **Ambiguous:** insufficient context where the agent should inspect first or ask one precise question.
4. **Composition:** a realistic request requiring this Skill plus one or more other capabilities, with no duplicate or conflicting procedure.

Record expected selection, actual selection, relevant references loaded, actions/outputs, and evidence. Keep deterministic structural tests separate from model-based semantic evaluation; never label a prompt fixture as proof of model behavior unless it was actually run against the intended host/model.

## 6. Audit conclusion so far

The current 13 Skills contain useful domain knowledge and safety procedures, but the architecture mixes at least four distinct concerns: task workflows, universal execution contracts, policy references, and host/distribution mechanics. The highest-risk issue is not character count; it is that the current catalog and source layout may describe a portable Skill system without ensuring native discovery in each target harness.

Do not rewrite the Skills until the discovery/install contract and responsibility taxonomy are selected. Do not preserve the current boundaries by default.

## 7. First-pass behavioral evaluation fixtures

These fixtures define expected routing for the current catalog. They are a starting test set, not proof that any model currently selects the Skills correctly. Run them against each supported harness after the discovery/install contract is established.

| Capability under test | Positive prompt (should activate) | Near-negative prompt (should not activate) |
|---|---|---|
| github-operation-routing | "The GitHub connector cannot delete this protected ref. Determine the authorized route and complete the deletion through the configured Gateway." | "Explain the difference between Git branches and tags conceptually; do not inspect or change a repository." |
| engineering-standards | "Define testable acceptance criteria and security/provenance constraints for this non-trivial architecture change." | "Fix a spelling mistake in one Markdown heading." |
| engineering-evidence | "Verify this PR is complete using its exact head SHA, required checks, merge commit, and linked Issue evidence." | "Explain what a Git commit is without making a completion claim." |
| issue-creation-decision | "Review these proposed backlog items and decide which deserve Issues, which are duplicates, and which are owner-only follow-ups." | "Add a thank-you comment to an existing Issue; do not change backlog disposition." |
| dataset-readiness | "Assess whether this named public dataset is fit for a specified forecasting task, including rights, representativeness, and quality." | "Design a product's general data ingestion API without evaluating a particular dataset." |
| data-enablement | "Design a self-hosted product workflow for users to bring, qualify, version, and evaluate their own data." | "Assess the suitability of one named dataset only; do not design product ingestion." |
| cli-data-efficiency | "Fix the CLI dashboard's paginated API loading, N+1 calls, stale cache behavior, and terminal table width." | "Optimize CPU usage in a backend request handler that does not retrieve or render remote data." |
| prebuilt-image-external-acceptance | "Deliver a digest-pinned OCI image that runs on a separate host without host-side project dependencies and prove the external runtime contract." | "Fix a Docker Compose developer environment that is tested only in local CI." |
| actions-policy-blocker-remediation | "The workflow is rejected before jobs are created; exact run evidence points to an Actions event policy. Diagnose and remediate without weakening security." | "A pytest step starts and fails with an assertion error." |
| commit-message-audit | "Audit all PR commit subjects and titles, identify safe unmerged violations, and implement target-specific enforcement." | "Suggest a Conventional Commit subject for one new feature commit." |
| branch-policy-implementation | "Define and implement a target-specific branch naming policy, validator, tests, and PR CI gate while preserving legacy work." | "Delete one already-merged stale branch without changing branch naming policy." |
| repository-governance-repair | "Audit an existing repository's rulesets, permissions, contribution controls, and agent operability, then repair verified gaps." | "Adopt the portable engineering baseline in a repository that has no baseline today." |
| apply-engineering-standards | "Assess an existing repository against the portable engineering baseline and implement the justified missing controls." | "Repair only a verified Actions event-policy startup blocker." |

### Composition scenarios

1. **Branch-policy rollout:** `branch-policy-implementation` owns the domain workflow; engineering standards applies only where it contributes requirements; evidence rules apply when verifying exact-head checks and reporting completion. Routing is needed for actual GitHub operations, not for a purely conceptual explanation.
2. **Dataset-backed product capability:** `dataset-readiness` is selected only when a named dataset's suitability is in scope; `data-enablement` is selected when the product's user-owned-data intake/qualification/lifecycle architecture is also in scope. Neither should be activated solely because the word "data" appears.
3. **External OCI delivery:** `prebuilt-image-external-acceptance` owns image and external-host acceptance; evidence rules apply to claims about CI, digest, host execution, and acceptance. Registry incident diagnostics should load only if the relevant failure occurs.
4. **Repository-wide baseline repair:** distinguish `repository-governance-repair` from `apply-engineering-standards` using the user's requested outcome and actual gap map. If both activate for the same undifferentiated request, the trigger taxonomy is not sufficiently discriminative.

For every fixture, record: expected Skill set, actual Skill set, whether an unnecessary Skill body was loaded, whether a required reference was loaded at the right stage, whether instructions conflicted, whether the task completed, and whether evidence supports the final claim. Track false positives and false negatives separately.

Model-based evaluations must record host, model/version, date, prompt, context, selected Skills, and result. Keep them separate from deterministic CI; do not turn one successful sample into a universal guarantee.


## 8. Final dispositions after architecture and package review

| Previous Skill | Disposition | Evidence-based reason | Implemented location |
|---|---|---|---|
| github-operation-routing | Retain, narrow trigger | Route selection is distinct, but loading it before every routine GitHub action contradicted conditional activation and duplicated always-on guidance. | .agents/skills/github-operation-routing/SKILL.md |
| engineering-standards | Retain | Small, independently useful cross-cutting contract with a distinct standards-decision trigger. | .agents/skills/engineering-standards/SKILL.md |
| engineering-evidence | Retain | Small, independently useful evidence/verification contract; not a universal preamble. | .agents/skills/engineering-evidence/SKILL.md |
| issue-creation-decision | Restructure with references | Its decision procedure remains one coherent backlog workflow; detailed capability preflight, decision model, authoring, and reconciliation are loaded by phase. | .agents/skills/issue-creation-decision/ |
| dataset-readiness | Retain | Distinct named-dataset fitness assessment, not product architecture. | .agents/skills/dataset-readiness/SKILL.md |
| data-enablement | Restructure with references | One end-to-end product capability; RFC is the architecture source of truth, while onboarding/domain adaptations are optional references. | .agents/skills/data-enablement/ |
| cli-data-efficiency | Retain | Distinct remote-data retrieval, cache, snapshot, and terminal-rendering workflow. | .agents/skills/cli-data-efficiency/SKILL.md |
| prebuilt-image-external-acceptance | Restructure with references | Core external acceptance remains coherent; registry diagnostics and transfer optimization are incident-only references. | .agents/skills/prebuilt-image-external-acceptance/ |
| actions-policy-blocker-remediation | Retain | Narrow, evidence-triggered event-policy startup blocker with distinct security boundary. | .agents/skills/actions-policy-blocker-remediation/SKILL.md |
| commit-message-audit | Restructure with references | Target-specific audit/enforcement is coherent; reusable baseline and detailed CI contract are on-demand. | .agents/skills/commit-message-audit/ |
| branch-policy-implementation | Retain | Branch naming policy has a distinct target-specific rollout and migration contract. | .agents/skills/branch-policy-implementation/SKILL.md |
| repository-governance-repair | Merge | Overlapped with baseline adoption as a repository-wide audit/repair entry point; unique procedure remains a mode reference. | .agents/skills/repository-engineering-governance/references/governance-repair.md |
| apply-engineering-standards | Merge | Same repository-wide assessment lifecycle; unique baseline adoption procedure remains a mode reference. | .agents/skills/repository-engineering-governance/references/baseline-adoption.md |

### Corrected host discovery facts

The earlier audit's simplified statement that Copilot, Claude, and Codex each have one exclusive directory was incomplete. Current official documentation distinguishes VS Code harness-specific paths from broader Copilot CLI/app/cloud support. Codex also documents repository, user, admin, and system scopes and supports symlinked Skill folders. The implementation therefore chooses the Codex-native .agents/skills canonical path and documents optional host-specific installation instead of creating every possible mirror in every repository.

The gh skill command is public preview (GitHub documents version 2.90.0 or later), supports install/update/pin and provenance metadata, and is optional. Bootstrap does not require it. Consumers using native .agents/skills receive canonical package updates through the existing reviewed Bootstrap template-update flow.
