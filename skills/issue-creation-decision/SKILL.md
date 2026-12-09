---

## Invocation and applicability

**Category:** Backlog & Issue Management.  
**Trigger:** Before creating, splitting, retaining, closing, or deferring Issues, or when deciding whether proposed work belongs in the actionable backlog.  
**Do not invoke:** Routine Issue comments/labels, implementation that does not change backlog disposition, or a request with no Issue decision.

name: issue-creation-decision
description: Decide whether proposed work warrants a GitHub Issue and create, split, retain, close, or defer backlog items only when justified. Invoke for explicit Issue/backlog disposition decisions, not routine implementation.
---

# Issue Creation Decision

## Mission

Keep GitHub Issues as an executable engineering backlog, not a parking lot for every uncertainty, future possibility, external approval, or owner-operated release action.

This skill is a decision and authoring procedure. It must be run against the live target repository and the user's current scope. It does not impose a universal branch policy, label taxonomy, project definition of done, or release process.

## Invocation

Examples:

- "Read `skills/issue-creation-decision/SKILL.md` and decide whether these proposed tasks should become Issues in `OWNER/REPO`."
- "Before normalizing the backlog in `OWNER/REPO`, apply the issue-creation decision skill."
- "Review the open Issues in `OWNER/REPO` and remove planning noise using this skill."

The explicitly named repositories and tasks are the scope allowlist. Do not silently expand scope.

## Mandatory operation routing

Read `https://github.com/mojtaba-arvin/github-repository-bootstrap/blob/main/skills/github-operation-routing/SKILL.md` before any GitHub mutation. Use the connected GitHub Integration directly for ordinary repository/Issue/PR reads and collaboration; use target-local Task-v1 only for fixed read-only `inspect`, `test`, and `build`; use central Gateway only for privileged operations registered in its live capability catalog. Task-v1 installation and central Gateway availability are independent.

Do not route ordinary Issue/PR work through Gateway merely because it exists. Do not use Task-v1 or raw REST/`gh api` for privileged administration. Verify target visibility, exact operation, actor, permission, scope, and Inbox privacy before Gateway submission. A public Gateway Inbox must not receive private/internal/unknown target metadata. If a required Gateway capability is missing, extend Gateway when authorized or report the exact blocker; do not invent a manual workaround. Owner-run commands are exceptional and require a genuine owner-local action or explicit fallback authorization.

Read back every mutation and verify exact-head PR/workflow evidence. Use the shared `AVAILABLE_VERIFIED`, `INSTALLED_UNVERIFIED`, `APPLIED_UNVERIFIED`, and `BLOCKED_*` capability states.

## Non-negotiable principles

- **An Issue represents actionable work.** It must describe a change, investigation, verification, decision, or deliverable with a responsible actor and observable outcome.
- **Do not create an Issue merely because something is unknown.** First determine whether resolving that uncertainty is necessary for the current product scope and whether an authorized actor can resolve it.
- **Do not turn unavailable external actions into development blockers.** A publisher review, app-store approval, physical-device session, customer sign-off, legal approval, or owner-controlled credential/signing action is not automatically a software-development task.
- **Separate product completion from optional release operations.** A product can meet its software Definition of Done while optional publication, signing, marketplace distribution, or physical acceptance remains available as a later owner-operated activity.
- **Agent-solvable work stays actionable.** If the agent can inspect source, documentation, public contracts, implement a safe adapter, add automated tests, or document a verified limitation, do that work instead of creating a waiting Issue that merely asks someone else to investigate.
- **Never fabricate evidence.** A closed Issue must not imply a physical test, third-party approval, signed artifact, production use, or external acceptance that did not occur.
- **No ping-pong.** Resolve routine scope and engineering questions from repository evidence. Ask the owner only for a genuinely owner-controlled decision or authorization.
- **Preserve history.** Do not silently delete or rewrite existing Issues. Close or retitle only after reading the full Issue, comments, links, related PRs, and current evidence; explain the disposition in a comment.
- **Follow target governance.** Read the repository's `AGENTS.md`, contribution rules, issue templates, labels, roadmap, security policy, and release policy before creating or mutating Issues.

## Phase 0 — Establish repository and backlog context

1. Verify the exact repository and default branch.
2. Read target-local governance and issue templates.
3. Inspect the proposal's source: user request, roadmap, bug report, code gap, release checklist, or external request.
4. Search existing open and relevant closed Issues, PRs, commits, milestones, and discussions for duplicates or canonical tracking items.
5. Inspect current implementation and tests when the proposal describes a code gap or claimed defect.
6. Determine whether the repository is active, archived, or in maintenance mode.
7. Record uncertainty explicitly. Missing access or incomplete search is not proof that no related Issue exists.

Do not create an Issue until duplicate discovery and target policy checks are complete.

## Phase 0A — Agent capability and access preflight (mandatory)

Before creating, retaining, assigning, or reporting any Issue as unfinished work, evaluate the exact next action against the agent's **current** capabilities and access. This is a mandatory precondition, not an optional note.

Record these facts for each proposed next action:

- **Action:** the smallest concrete operation that would move the item forward.
- **Actor:** agent/contributor, owner, customer/operator, or named third party.
- **Required capability/access:** repository permission, connected tool/API, public URL, private credential, account/property role, payment authority, signing key, physical device, production environment, or external approval.
- **Currently available:** whether that exact capability/access is available in this session and authorized for this task. Do not assume a secret, account, permission, production URL, device, or connector is available merely because the repository documents how to use it.
- **Agent-executable remainder:** repository-side code, tests, public-contract inspection, documentation, mock-based verification, configuration validation, or other work the agent can complete without the missing capability.
- **Lifecycle boundary:** software completion, specifically requested release/deployment, or optional post-completion operation.

### Capability decision rules

1. **Do not create an Issue just to request access or wait.** Missing owner-provided production URLs, private API keys/secrets, account/property permissions, signing keys, payment authorization, physical-device access, or third-party responses are not standalone development Issues by default.
2. **Do not claim inability too early.** Inspect the connected tools, repository permissions, public documentation, existing configuration, workflows, and local/mock test paths first. If an available authorized tool can perform the operation, perform it. A generic statement such as "the agent cannot access production" is not sufficient without checking current capabilities.
3. **Execute the repository-owned portion now.** Implement and test adapters, collectors, workflows, safe configuration, documentation, and simulations that are possible without the missing owner/third-party capability. Clearly label mocks and simulations; never present them as live evidence.
4. **Keep owner/third-party operations outside the active engineering backlog by default.** Put optional actions in an existing operator/release checklist. Create a separate Issue only when the user explicitly asks to track the operation, target governance requires it, or an authoritative current requirement makes it a mandatory gate and the Issue has a concrete owner and evidence procedure.
5. **Do not convert missing access into a false blocker.** If the software meets its agreed scope without the unavailable operation, classify it as OWNER_ONLY_ACTION, THIRD_PARTY_ACTION, or optional POST_COMPLETION_REAL_WORLD_ACCEPTANCE as appropriate. Do not report it as unfinished agent-owned work.
6. **Reconcile existing waiting Issues.** When an existing Issue contains only an optional unavailable-to-agent operation and no repository-owned work remains, add a durable comment explaining the capability/access boundary and evidence not obtained, then close it with `not_planned`. This is a planning disposition, not proof that the external action occurred or passed. If the user explicitly requires it to remain tracked, retain it as non-blocking and remove false blocker metadata/relationships.
7. **Continue independent work.** A missing owner/third-party capability can block only the exact action that consumes it. Continue every independent, authorized, agent-executable task in the current request; do not end the run after reporting the missing access.
8. **Ask only for a genuine authorization or decision.** If the user must supply a credential, grant access, identify a private production endpoint, or make a mandatory scope decision, state the single exact action required. Do not create a placeholder Issue or repeatedly ask for information that is not needed for independent work.

### Required disposition example

If a repository already contains a tested optional integration and the only remaining step is an owner configuring a secret and granting access to a production account, the correct action is to document the operator procedure and close any development-only waiting Issue as `not_planned`. Do not create another Issue for "run production verification" unless the user explicitly makes that live operation a required acceptance gate or requests tracking. Never fabricate the live result.

**Stop condition:** no Issue may be created or retained as active agent-owned work when its next action is exclusively an unavailable owner/third-party operation and the operation is not an explicitly mandatory current-scope gate.

## Phase 1 — Classify the proposed work

Assign exactly one primary class:

### A. CORE_IMPLEMENTATION

A product/code/configuration/documentation change required by the agreed product scope.

Examples: implement a missing API, fix a reproducible crash, enforce tenant isolation, add a required migration, or document supported local installation.

Normally create an Issue when the work is not already tracked and is large enough to benefit from independent prioritization, ownership, or review. Tiny changes may be handled directly in an existing task or PR if repository policy permits.

### B. AGENT_SOLVABLE_INVESTIGATION

An investigation the agent can perform using available source, tests, public documentation, tools, or repository access.

Examples: inspect an SDK contract, determine whether a workflow can validate an archive, test a compatibility adapter, or establish which configuration fields are actually required.

Do not create a long-lived waiting Issue that says only "investigate" when the agent can perform the investigation now. Perform it, then:
- create a bounded implementation Issue only if a real follow-up remains;
- record a concise result in the canonical parent Issue/PR/docs; or
- close an existing investigation Issue with the evidence and disposition.

If the investigation is too large for the current authorized task, create a time-bounded, evidence-producing investigation Issue with explicit questions and a stop condition.

### C. AUTOMATED_ACCEPTANCE

A test, static check, contract test, simulation, reproducible benchmark, CI workflow, or other repeatable validation that can be run by an authorized contributor or CI.

This is valid backlog work when it tests a required product contract. State exactly what it proves and what it does not prove. Do not use a physical/manual acceptance Issue as a substitute for automated tests that the team can implement.

### D. OWNER_ONLY_ACTION

An action requiring the owner's identity, private credentials, signing key, physical access, legal consent, payment authorization, account ownership, or explicit product decision.

Examples: signing a production artifact with the owner's private key, granting a publisher account, approving paid infrastructure, or testing on a device only the owner possesses.

Do not make this a software implementation blocker or a required development Issue by default. Keep it as:
- an optional release checklist/manual operation in the target's release documentation; or
- a clearly marked owner-action item in an existing release tracker, only if the repository has a deliberate mechanism for such tasks.

Create a separate Issue only when the owner explicitly asks to track the operation, it has a concrete due date/owner workflow, or the target's governance requires it. State that software completion does not depend on it unless the user explicitly says otherwise.

### E. THIRD_PARTY_ACTION

An action controlled by an external publisher, marketplace, vendor, customer, regulator, hosting provider, or independent reviewer.

Examples: app-store review, marketplace approval, publisher export acceptance, vendor account activation, external certification, or a customer-operated installation.

Do not put the external party's response or approval on the critical path of software development unless the product scope explicitly requires that approval before the product can be considered complete.

Prefer:
- implement and automate every repository-side requirement that can be verified;
- document publicly verifiable requirements and unresolved contract details;
- identify the exact external dependency and what evidence would resolve it;
- keep submission/review/acceptance as an optional release or operations checklist.

Create an Issue only for a concrete repository-owned deliverable (for example, implement a documented API requirement), or when the user explicitly requests external follow-up tracking. Never create a generic Issue that waits indefinitely for an external party.

### F. POST_COMPLETION_REAL_WORLD_ACCEPTANCE

A manual test or acceptance action that can only happen on a physical device, separate host, production account, customer environment, or other real-world context unavailable to the agent.

First determine whether it is part of the product's actual Definition of Done or merely increases confidence after the software is complete.

If optional:
- do not keep an open development Issue for it;
- document it as an optional post-completion acceptance/release checklist;
- close an existing blocker Issue as `not_planned` (or the target's equivalent) with an explicit explanation that closure is a planning disposition, not evidence that the test passed;
- state that any future reproducible defect report should create a new defect Issue tied to the exact released version/build, source SHA, environment, and reproduction evidence.

If mandatory by explicit product requirement, safety/regulation, or user decision:
- keep it visible as a separate acceptance gate;
- identify the person/entity who can perform it;
- state the exact evidence required and why automated evidence is insufficient;
- do not claim the product is fully accepted until it is performed.

Do not classify a manual test as mandatory solely because it is desirable, conventional, or not yet performed.

### G. FUTURE_CONTINGENCY_OR_HYPOTHETICAL

A possible future feature, speculative compatibility concern, hypothetical bug, or unconfirmed enhancement without an approved current-scope outcome.

Do not create an active development Issue. Put it in an approved ideas/roadmap mechanism if one exists, or leave it untracked until the user prioritizes it.

A real defect reported later should be tracked when it exists; do not pre-create a placeholder Issue for a hypothetical future report.

## Phase 2 — Decide whether an Issue is justified

Create a new Issue only if all applicable conditions are true:

1. The work is within the user's authorized scope or an approved roadmap.
2. A concrete actor can perform the next action.
3. The next action is sufficiently understood to be actionable.
4. The outcome can be observed or verified.
5. No existing Issue/PR already owns the same deliverable.
6. The work is not merely an optional owner-only or third-party operation.
7. The task is large/independent enough to warrant an Issue under target conventions.

If any condition fails, do not create an active task Issue. Record the reason in the canonical tracker or report the single missing owner decision when necessary.

### Mandatory versus optional decision

For every acceptance criterion or external dependency, answer:

- Is it explicitly required by the user, product contract, law/regulation, security policy, or target governance?
- Does the software remain useful and meet its agreed Definition of Done without it?
- Can the agent implement or verify an equivalent automated contract?
- Who controls the remaining action: agent/contributor, owner, or third party?
- What exact evidence would prove completion?
- Is the activity a development requirement or a post-completion operational/release step?

Do not infer "mandatory" from an existing Issue, milestone, label, old roadmap entry, or a common industry practice. Confirm the authoritative requirement.

### Product completion, release readiness, and post-completion boundary

Treat these as three separate lifecycle outcomes. Never collapse them into one generic `done`, `acceptance`, or `production-ready` gate.

1. **Software/product completion:** the agreed in-scope product behavior is implemented, repository-owned documentation/configuration is complete, and all feasible automated checks for the agreed contract pass. This is the normal engineering Definition of Done.
2. **Release/deployment readiness:** packaging, deployment instructions, security/reliability controls, provider compatibility, publication preparation, and other release-specific requirements. A release gate blocks a release only when the user, product contract, law/regulation, security policy, or target governance explicitly requires it. It does not automatically block implementation completion.
3. **Post-completion real-world acceptance or owner operation:** physical-device/customer-environment testing, owner-operated installation, production credentials, private signing keys, account activation, marketplace submission, and similar actions unavailable to the agent. These are optional follow-up operations unless an authoritative requirement explicitly makes them a gate.

Before creating or retaining any Issue that could block a milestone, release, or project completion, record for that specific criterion:

- **Requirement source:** the exact user decision, product contract, law/regulation, security policy, or target-governance clause that makes it mandatory. A pre-existing Issue, milestone, label, roadmap entry, common practice, or an agent's preference is not an authoritative requirement.
- **Lifecycle boundary:** software completion, release/deployment, or post-completion operation.
- **Responsible actor:** agent/contributor, owner, customer/operator, or named third party.
- **Evidence:** the exact artifact, test, approval, or observation that proves the criterion; distinguish automated evidence from real-world evidence.
- **Dependency effect:** whether it blocks implementation, software completion, release only, or nothing in the current scope.

If no authoritative mandatory requirement can be found, default to **non-blocking**. If the requirement is genuinely ambiguous and only the owner can decide, preserve it as UNKNOWN and ask one concise decision question; do not silently promote it to a blocker. Do not infer mandatory status from a milestone assignment, `blocked` label, dependency link, or wording such as "acceptance required".

### Critical-path and dependency integrity

- Create a `blocks` relationship only when the dependent deliverable cannot be implemented or considered complete without the prerequisite. Explain the technical or authoritative reason.
- Do not use milestone membership, labels, roadmap ordering, parent-child relationships, or project-board status as an implicit substitute for a verified dependency.
- Keep optional release and post-completion tasks out of software-completion milestones and critical-path dependency chains. If the repository has no separate release/operations tracker, document the activity in the appropriate release checklist instead of inventing a development blocker.
- A task can be useful and worth tracking without being a completion gate. State its non-blocking lifecycle boundary in the Issue body and use target-local metadata consistently.
- Recheck both directions of every proposed dependency: what this Issue blocks, and what is claimed to block this Issue. Remove only relationships that are demonstrably incorrect and preserve history with an explanatory comment.

### Optional provider and hosting compatibility

When a proposal mentions hosting vendors, regional providers, cloud services, external APIs, or deployment environments:

1. Inventory the product's actual integration points first. Do not create a broad provider-readiness Issue for services the codebase does not use or need.
2. Separate repository-owned readiness (configuration validation, provider-neutral interfaces, deployment documentation, contract tests, timeout/retry/auth/failure handling) from vendor-owned actions (account creation, paid plan, credentials, live service activation, approval, or production access).
3. Execute repository-owned inspection, documentation, and automated tests when the agent has the source, public documentation, and tools to do so. Do not create a waiting Issue that merely asks for work the agent can perform now.
4. Keep optional providers disabled by default and replaceable where consistent with product scope. The core product must continue to work in its agreed local/offline/self-hosted mode without optional provider credentials unless the user explicitly defined that provider as mandatory.
5. Use mocks/local test services to prove only the contracts they actually exercise. Label live vendor compatibility as verified only after real evidence from that provider; otherwise call it documentation-only, simulated, or unverified.
6. Do not make live vendor credentials, account access, network access, quotas, paid resources, or provider approval prerequisites for software completion unless the authoritative product requirement explicitly says so.
7. If a concrete provider integration is mandatory, create a bounded repository-owned implementation/verification Issue with exact provider contract and evidence. Track any external account/approval action separately and do not conflate the two.

### Actionability and ownership matrix

| Next action owner | Can the agent progress now? | Default treatment |
|---|---|---|
| Agent/contributor | Yes | Execute now when authorized; create an Issue only for a real bounded deliverable not already tracked |
| Agent/contributor | No, due to missing repository evidence/tool access | Record the exact access/tool blocker; do not mislabel it owner-only or third-party |
| Owner | No | Optional owner checklist by default; separate Issue only on explicit request or required governance |
| Third party | No | Optional external release/operations checklist by default; track only explicit follow-up or repository-owned preparation |
| Customer/physical environment | No | Separate acceptance gate only if explicitly mandatory; otherwise post-completion checklist |

## Phase 2A — Pre-creation completion-gate audit

Run this audit for every proposed Issue, especially tasks named "physical acceptance", "production signing", "provider compatibility", "deployment readiness", "certification", "customer validation", or "release".

1. Write down the agreed software/product Definition of Done from current user intent and target-local requirements. Do not invent a project-wide DoD when none exists; state the narrow scope being planned.
2. List each proposed acceptance criterion and classify it as:
   - required for software completion;
   - required only for a specifically requested release/deployment;
   - optional post-completion confidence/operations;
   - hypothetical/future contingency; or
   - UNKNOWN pending one genuine owner decision.
3. For every criterion marked required, cite the exact authoritative source and explain why automated repository evidence cannot satisfy it (when proposing a manual/external gate).
4. Confirm the actor who can perform the next action is available and authorized. If the only actor is an owner or third party, apply the OWNER_ONLY_ACTION / THIRD_PARTY_ACTION rules rather than assigning the task to the agent.
5. Search for existing Issues and relationships that may accidentally make the optional task a blocker. Inspect milestone, labels, parent/child links, dependency links, project status, and roadmap references where accessible.
6. If the criterion is optional, do not create an active development Issue by default. Use a release/operations checklist or a clearly non-blocking follow-up only when explicit tracking is requested or target governance requires it.
7. If an existing Issue already represents an optional action, choose the correct non-completion disposition under Phase 4. A planning closure is not a test pass; do not leave it open solely to preserve visibility.
8. Verify that every remaining active Issue has a concrete next action, responsible actor, observable outcome, and accurate lifecycle boundary.

**Stop condition:** do not create or retain a completion-blocking Issue when its mandatory status has no authoritative source. Preserve uncertainty explicitly rather than converting it into a roadmap gate.

## Phase 2B — False-blocker audit and execution continuity

This phase is mandatory whenever the agent is deciding whether an Issue, dependency, milestone, label, comment, or acceptance gap blocks current work. It is also mandatory when a roadmap run reports that it cannot progress.

### A blocker is a proven dependency, not a status word

Do not call an item a blocker merely because:
- an Issue is open, has a `blocked` label, belongs to a milestone, appears in a roadmap, or is linked from a parent tracker;
- an older Issue body/comment says "required", "gate", "acceptance", "pending", or "blocked";
- a test, device session, credential, approval, artifact, or external response has not been observed;
- the agent cannot personally perform an owner-only or third-party action;
- a related Issue is deferred, future-planned, hypothetical, or outside the current product scope.

A blocker claim is valid only when **all** of the following are established from current evidence:

1. **Current-scope relevance:** the blocked deliverable is explicitly part of the user's current request or the currently approved product scope. A deferred roadmap lane is not automatically current scope.
2. **Authoritative necessity:** an exact user decision, current product contract, security/safety requirement, law/regulation, or target-governance rule makes the prerequisite mandatory. An Issue, milestone, label, old comment, or customary practice is not sufficient authority by itself.
3. **Causal dependency:** explain the concrete technical or acceptance reason the next deliverable cannot be implemented, tested, merged, or released without this prerequisite. State which lifecycle boundary is affected: implementation, software completion, a specifically requested release, or none.
4. **Actionable owner and next step:** identify who controls the prerequisite and the exact action/evidence needed. If the action is unavailable to the agent because it belongs to the owner or a third party, it does not block independent repository work.
5. **Current state:** re-fetch the Issue, linked PR/checks, and relevant target evidence. Do not rely on cached reports or old comments.

If any condition is missing, classify the item as **NON_BLOCKING**, **DEFERRED**, or **UNKNOWN** (whichever is accurate); do not promote it to a blocker. If only one owner decision can resolve a genuinely mandatory ambiguity, ask one concise question, but continue unrelated work.

### Closed and superseded Issues cannot silently return as blockers

- A closed Issue with state reason `not_planned` is a planning disposition, not a test pass. It is not an active blocker and must not be re-opened or reintroduced as a gate unless a new authoritative requirement or user decision changes the scope.
- A closed `completed` Issue is not a blocker for its completed scope unless fresh evidence demonstrates regression or incomplete acceptance.
- A `status:deferred` label or equivalent target-local metadata means the work is intentionally outside the active delivery path unless the repository's current policy explicitly says otherwise.
- When a later, explicit disposition comment or decision supersedes older Issue text/comments, use the latest authoritative decision. Historical wording must not override it.
- If the original Issue body or parent tracker still presents a closed/non-blocking item as a current gate, add a dated reconciliation comment and correct the current body/labels/parent tracker where appropriate. Preserve history; do not silently erase the old rationale.
- A closure comment must say whether closure means completed acceptance or not planned. Never let a `not_planned` closure imply that an unperformed physical, signed, customer, or publisher test passed.

### Evidence gap versus execution blocker

Use these definitions consistently:

| Observation | Correct classification by default | When it can become a blocker |
|---|---|---|
| No physical-device result, while current scope is software implementation and CI/simulator coverage is available | Evidence gap / optional post-completion acceptance | An explicit current DoD, safety/regulatory rule, or user instruction requires that exact physical test |
| No owner signing key, production credential, account access, or payment authorization | Owner-only release operation | The user explicitly requested that signed/live release now and authorized the required operation |
| No publisher/vendor/customer response | Third-party evidence gap | The current product contract or explicitly requested release requires that response |
| CI is queued or running on the exact current head | WAITING validation, not a source blocker | It blocks merge only if target governance requires the check; independent work continues |
| A check failed on the exact current head | Actionable validation failure | It blocks only the affected merge/release path; investigate/fix it and continue independent work |
| A closed `not_planned` Issue remains linked from an old roadmap comment | Historical context | Never, unless new authoritative scope explicitly reactivates it |
| An optional feature depends on a draft external contract | Deferred optional feature | Only if the user makes that feature part of the current required scope |

Simulator/CI evidence must be described only for what it actually proves. Do not claim physical acceptance from simulator tests; equally, do not treat the absence of physical acceptance as a software-development blocker when physical acceptance is optional.

### Mandatory execution-continuity rule

A false or unavailable blocker must never stop the entire repository execution loop.

1. Reconcile the candidate blocker now: read its body, full comments, state reason, labels, milestone, linked PRs, parent tracker and current evidence.
2. If it is optional/deferred/owner-only/third-party and no explicit tracking requirement exists, add an explanatory GitHub comment and close it with the target's appropriate non-completion reason (normally `not_planned`). If the user explicitly wants it tracked, retain it as clearly non-blocking and remove misleading blocker metadata/relationships.
3. Correct stale parent-roadmap wording and dependency links where the target tools/policy permit. Do not leave an old parent comment as the only current status source when it still calls the item a gate.
4. Re-fetch the changed Issue and parent tracker to verify the state and explanation.
5. Immediately continue to the next independent, authorized, agent-executable work item in the requested scope. Do not wait for the owner/third party and do not end the run after reporting the classification.
6. If the candidate is a real blocker for one workstream, quarantine only that dependent workstream. Continue independent Issues, tests, docs, and implementation.
7. If no executable task remains, report **NO CURRENTLY AUTHORIZED EXECUTABLE WORK** and list deferred items accurately. Do not label the repository globally blocked merely because deferred work exists.
8. Do not invent a feature or create a placeholder Issue just to appear busy. Use the existing approved actionable backlog and user-authorized scope.

A run is not complete after merely identifying false blockers. The GitHub backlog/parent tracker must be reconciled, and all independent work that is authorized and executable in the current request must be advanced before reporting.

### Required false-blocker reconciliation record

For each corrected item, record in a GitHub comment (and parent tracker when relevant):

- Issue number and URL;
- current state and state reason;
- the exact earlier wording/metadata that caused the false blocker (quote only the necessary short phrase);
- authoritative current-scope/Definition-of-Done decision;
- lifecycle boundary and responsible actor;
- why it does or does not causally block the current deliverable;
- evidence that remains unperformed, without implying it passed;
- final disposition and the next independent executable action.

Do not rely on a chat-only explanation. GitHub is the durable source of truth.

## Phase 3 — Create a high-quality Issue

Use the repository's existing templates and labels. Do not impose a global title format or label set.

A task Issue should normally contain:

- **Outcome:** user/product value and the observable end state.
- **Scope:** what is included and explicitly excluded.
- **Current evidence:** relevant code paths, behavior, logs, source links, or existing decisions.
- **Acceptance criteria:** testable, bounded, and phrased as outcomes rather than vague activity.
- **Verification:** exact automated/manual method and the limits of what it proves.
- **Dependencies:** only real prerequisites; identify their owner and whether they block implementation or only release.
- **Ownership:** the actor able to perform the next step.
- **Definition-of-Done impact:** whether this is required for software completion, release readiness, or optional post-completion operation.

Avoid:
- "make production ready" without concrete outcomes;
- "verify everything" without a test matrix;
- a list of unrelated deliverables in one Issue;
- acceptance criteria that require unavailable credentials or third-party approval when those are not mandatory;
- vague future bug placeholders;
- treating "not tested on my device" as a defect without a reproducible failure.

### Suggested Issue structure

Adapt to the target template; this is a content guide, not a mandatory literal template:

```markdown
## Outcome
[Observable user/product outcome]

## Scope
- Included:
- Excluded:

## Current evidence
[Relevant implementation, reproduction, decision, or source references]

## Acceptance criteria
- [ ] [Testable outcome]
- [ ] [Testable outcome]

## Verification
[Automated/manual method, exact environment, and what it does not prove]

## Dependencies and ownership
[Only real dependencies; identify who controls each action]

## Completion boundary
- [ ] Required for software Definition of Done
- [ ] Required only for release/publication
- [ ] Optional post-completion operation
```

For Issues that are optional owner/third-party/manual acceptance tasks, prefer a release checklist over a development Issue. If the user explicitly requests an Issue, label and describe its non-blocking status using target conventions.

## Phase 4 — Reconcile existing Issues

For every existing Issue that falls within the reviewed scope:

1. Read the full body, comments, labels, milestone, linked PRs, parent/child relationships, and relevant history.
2. Re-evaluate the original requirement against current user intent and authoritative target policy.
3. Determine whether it is core implementation, agent-solvable investigation, automated acceptance, owner-only, third-party, optional real-world acceptance, or hypothetical.
4. Compare its acceptance criteria with implementation and evidence. Separate what is proven from what remains untested.
5. Check for duplicates, superseding work, and existing canonical tracking.
6. Choose one disposition:
   - KEEP_ACTIONABLE
   - REWRITE_TO_ACTIONABLE_SCOPE
   - SPLIT_INDEPENDENT_DELIVERABLES
   - MOVE_TO_OPTIONAL_RELEASE_CHECKLIST
   - OWNER_ONLY_WAITING (only if required and target policy supports it)
   - THIRD_PARTY_WAITING (only if required and target policy supports it)
   - CLOSE_COMPLETED (verified acceptance actually met)
   - CLOSE_NOT_PLANNED (not required in current scope; not a claim of test success)
   - DUPLICATE_OR_SUPERSEDED
   - UNKNOWN_PRESERVE (insufficient evidence)
7. Add a comment explaining the decision, evidence, remaining limitations, and whether closure is a planning decision or verified completion.
8. Update title/body/labels/state only through the target's normal governance. Preserve links and historical context.

Never close an Issue as completed merely because it is optional. Use the repository's appropriate not-planned/withdrawn disposition. Never close an Issue as not planned if it is actually a required security, correctness, compliance, or user-requested acceptance gate.

## Phase 5 — Convert mandatory real-world acceptance into a precise gate

When the owner confirms a physical/external action is mandatory:

1. Keep software implementation and real-world acceptance as distinct workstreams.
2. State why source-level and CI tests cannot prove the required property.
3. Define the exact target build/version/source SHA and environment.
4. Define the operator and access needed.
5. Define reproducible steps, expected result, failure evidence, and pass criteria.
6. Specify whether the gate blocks release, distribution, or all project completion.
7. Do not leave an unbounded "test on real device" Issue without a specific test objective and evidence format.
8. If the gate fails, create/track a defect against the exact tested build and preserve raw evidence.

## Phase 6 — Verify the backlog after changes

After creating or mutating Issues:

- Re-fetch every changed Issue and confirm its title, body, labels, state, and relationships.
- Verify newly created Issues are not duplicates and have actionable acceptance criteria.
- Verify optional owner/third-party actions do not accidentally block software completion.
- Re-run the critical-path audit across changed Issues, milestones, labels, parent/child links, dependency relationships, and roadmap references; verify optional owner-only, third-party, physical-acceptance, signing, publication, and provider actions are not prerequisites for software completion.
- Run Phase 2B against every claimed blocker and every stale parent-roadmap gate; confirm closed `not_planned` Issues and deferred lanes cannot be resurrected by old comments, labels, milestones, or links.
- Verify execution continuity: false/optional blockers were reconciled in GitHub and independent authorized work continued in the same run; if nothing remains executable, report that precise condition rather than a global blocker.
- For every remaining completion/release gate, verify its authoritative requirement source, responsible actor, exact evidence, and lifecycle boundary; do not infer necessity from metadata or historical backlog state.
- Verify optional provider integrations do not require live credentials/accounts for local/core use unless explicitly mandated by the product contract.
- Verify mocks/simulations are described only as simulated evidence and that no live provider/device/customer acceptance is claimed without real evidence.
- Verify mandatory acceptance gates remain visible and correctly owned.
- Verify issue links in parent trackers/roadmaps remain valid.
- Summarize counts by disposition and provide direct URLs.
- Clearly distinguish a closed-as-not-planned Issue from a completed/test-passed Issue.

Do not claim the backlog is normalized if search/inventory was incomplete. State exactly what could not be inspected.

## Final report

Report briefly:

1. New Issues created and why they passed the decision test.
2. Existing Issues retained, rewritten, split, or closed, with exact URLs.
3. Owner-only and third-party actions moved out of the development critical path.
4. Mandatory acceptance gates that remain and who controls them.
5. Evidence gaps and any incomplete inventory.
6. The resulting Definition-of-Done boundary.

The final report is not a substitute for GitHub updates. Perform authorized mutations and verify them before reporting.

## Consumer customization

Before applying this Skill to a target repository, check for `agent-customizations/skills/issue-creation-decision.md` at that target's repository root. If it exists, read it as an additive, target-specific extension. The canonical Bootstrap Skill remains the base contract. The extension may add product context, narrow scope, name local paths or commands, specify implementation preferences, and add acceptance criteria. It must not weaken canonical safety, privacy, security, authorization, evidence integrity, or target-local governance. On conflict, preserve the stronger control and report the conflict; do not edit the canonical Skill copy. Change this reusable procedure through a reviewed Bootstrap change; customize one consumer through its repository-owned extension file. Never put secrets in the extension.
