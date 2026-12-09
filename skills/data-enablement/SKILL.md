---
name: data-enablement
description: Design or implement a product's user-owned-data intake, qualification, provenance, lifecycle, privacy, evaluation, and self-hosted operating model. Invoke when data is a product capability or adoption blocker, not for dataset sourcing alone.
---

# Data Enablement Architecture

## Invocation and applicability

**Category:** Data Architecture & Product Enablement.  
**Trigger:** When a data-dependent product needs user/organization-owned data intake, qualification, provenance, lifecycle, privacy/tenancy, evaluation, or self-hosted onboarding designed or implemented.  
**Do not invoke:** Dataset sourcing research alone, a one-off dataset quality assessment, or unrelated product architecture.

## Mission

Make the target product useful with authorized data that its users or organizations already possess, without making maintainer-owned datasets or a central ecosystem data platform a prerequisite.

This is an end-to-end architecture and implementation Skill. Depending on the user's request, it can assess, plan, implement, test, document, and prepare a mergeable change. Do not stop at an assessment or roadmap when implementation was requested. It is not permission to redesign an unrelated product, build a generic data lake, create a shared runtime dependency, or invent product scope. Use the user's explicit repository allowlist and lifecycle goal. The target repository owns its implementation and its source of truth.

The detailed architecture baseline is [the Data Enablement Architecture RFC](../../docs/architecture/data-enablement.md).

## Boundaries with other skills

- Use this Skill for product architecture: intake, source adapters, quarantine, metadata/registry, technical validation, domain qualification, transformations, snapshots, lineage, evaluation and evidence.
- Treat external dataset sourcing, publisher access, rights/terms, and acquisition planning as a separate workstream. This Skill focuses on product ingestion architecture and does not depend on a separate research Skill.
- Use the target repository's roadmap-execution, issue-creation, branch, security, data-governance, and release procedures as applicable. Target-local governance always overrides generic examples here.
- Do not create a new source-discovery report merely because a BYOD feature is being designed. Do not claim a data source is available or licensed without source-specific evidence.

## Non-negotiable principles

1. **User-owned data first:** the product should support an authorized user bringing data they already possess wherever that makes product sense.
2. **No mandatory central platform:** each product remains independently runnable and self-hostable. Shared concepts do not imply shared services, packages, storage, accounts, or credentials.
3. **Domain specificity:** use project-specific schemas and qualification profiles. A common package/provenance envelope must not flatten audio, time series, sensors, telemetry, network measurements, or documents into one domain schema.
4. **No duplicate engines:** inspect and reuse existing readers, adapters, registries, fingerprints, artifact stores, evaluation runners, and evidence manifests. Add only the missing capability.
5. **Validity is not usefulness:** technical validation and qualification for a named capability are separate results.
6. **Evidence honesty:** ingestion and successful execution do not establish benchmark representativeness, scientific quality, clinical safety, production reliability, or customer acceptance.
7. **Private by default:** never assume user data may be shared, published, sent to CI, uploaded to GitHub, or used for training.
8. **Self-hosted core:** local functionality must not require optional cloud accounts, paid APIs, or hosted control planes unless the explicit product contract says otherwise.
9. **Scope reduction, not claim reduction:** preserve a useful deterministic, human-in-the-loop, local, diagnostic, or narrower workflow when a data-dependent advanced feature cannot yet be validated. Never weaken a safety or evidence threshold to make the scope appear complete.

## Phase 0 — Resolve scope and current repository state

1. Confirm the exact repository and user-authorized objective. Do not expand beyond the named repository list.
2. Read the root agent instructions, README, contribution guidance, architecture overview, ADR index, roadmap/work ledger, manifests, security/privacy/data policies, relevant CI, and release/Definition-of-Done rules.
3. Read only the active Issues, PRs, branches, and source files needed to understand the proposed data boundary. Preserve active work and ownership; do not edit overlapping paths or shared contracts without reconciliation.
4. Establish the current default branch SHA and the exact refs/blobs used for any later write.
5. Identify the lifecycle boundary: software completion, release readiness, external/physical acceptance, research evidence, or future capability.
6. Classify every data-related dependency as product-use input, implementation fixture, benchmark input, evidence prerequisite, or external owner/third-party action. These categories must not be conflated.

Do not begin with a blank-slate redesign. The objective of discovery is to locate the smallest viable change.

## Phase 1 — Classify the data dependency

Document:

- Product workflow/capability that needs data.
- User/operator who owns or can lawfully provide the data.
- Data modality and scale, including streaming versus batch.
- Source options already implemented and their supported contracts.
- Whether data is used for runtime operation, configuration, training, inference, evaluation, monitoring, or published evidence.
- Whether the product can have a useful non-data-dependent or lower-data-dependency workflow.
- Which claims require independent data, ground truth, real-world conditions, human review, hardware, or external authorization.

Classify sources as applicable:

| Source class | Examples | Required treatment |
|---|---|---|
| User or organization provided | Files, database exports, owned corpora | Private intake, ownership/rights declaration, retention and deletion |
| Public or research | Research corpus, public API, benchmark | Source-specific access, license, coverage and intended-use review |
| Partner supplied | Customer, supplier, lab, vendor | Agreement/consent, bounded transfer, provenance and access rules |
| Generated or synthetic | Fixtures, simulators, deterministic examples | Clearly label synthetic; use for software tests and limited robustness only |
| Live operational | Product telemetry, events, customer usage | Separate runtime controls, consent, tenancy, security, retention and observability |
| Maintainer contributed | Example data, curated benchmark | Same licensing, provenance and representativeness review as other data |

A source may have multiple roles, but its legal and evidence boundaries remain explicit.

## Phase 2 — Inspect existing capabilities before proposing new architecture

Build a compact evidence map:

| Concern | Existing implementation | Gap | Source evidence |
|---|---|---|---|
| Input formats / source adapters | | | |
| Intake safety / quarantine | | | |
| Schema or data contract | | | |
| Technical validation | | | |
| Domain qualification | | | |
| Metadata registry / catalog | | | |
| Raw and derived storage | | | |
| Fingerprinting / snapshots | | | |
| Provenance / lineage | | | |
| Transformation pipeline | | | |
| Evaluation runner and result registry | | | |
| Tenant / privacy / retention / deletion | | | |
| CLI / API / UI onboarding | | | |
| Local Docker / self-hosted path | | | |

For each claimed existing capability, inspect code and tests, not only README descriptions or Issue titles. Record whether it is implemented, tested, CI-verified, externally accepted, or merely planned.

Search for canonical Issues and PRs before proposing work. Reuse an existing Issue when it owns the same deliverable. A closed Issue is not proof of implementation; verify the merged code and acceptance evidence. An open Issue is not proof that the capability is absent; inspect current implementation.

Do not add another CSV loader if the product already reads CSV. Look for the real gap: onboarding, safety, qualification, provenance, snapshot linkage, access control, user feedback, or evaluation reproducibility.

## Phase 3 — Define the smallest useful BYOD workflow

State the first user journey in product terms. Examples:

- Select a local dataset or configure a permitted source.
- Inspect schema and preview only safe, bounded metadata/sample.
- Map input fields to the product's domain contract.
- Run technical validation.
- Show a capability-specific qualification report, including missing prerequisites and limitations.
- Save or reference a reproducible snapshot when needed.
- Run one useful product workflow or evaluation.
- Show the result, provenance and what it does not prove.
- Let the user remove the dataset and apply retention/deletion semantics.

Avoid building every step as a UI. A CLI, API, local folder convention, or guided file-based import may be the right first interface. Choose the simplest entry point consistent with existing users and deployment.

When full automation lacks data, narrow the workflow deliberately. Examples include:
- deterministic analysis or rules before model-driven automation;
- user-confirmed field mapping before inferred semantic mapping;
- sales-only forecast before inventory optimization;
- transcript-provided evaluation before claims about diarization or natural conversation;
- simulator replay before physical sensor claims;
- offline benchmark fixture before current production network claims.

Name excluded functionality and exact evidence needed to reopen it. Never fabricate missing data or silently lower a safety threshold.

## Phase 4 — Choose an adoption level

Use the smallest justified level from the RFC:

- **Level 0 — Direct input:** one stable local input, one workflow, simple validation.
- **Level 1 — Governed intake:** multiple sources or recurring imports need adapters, quarantine, manifests, provenance, and qualification.
- **Level 2 — Dataset workspace:** users need dataset discovery, preview, semantic mapping, reuse, permissions, and lifecycle management.
- **Level 3 — Managed data plane:** measured scale, concurrency, operational isolation, or governance justifies distributed workers/storage.

Record why the selected level is enough and which measured/product trigger would justify the next level. Do not introduce microservices, distributed queues, data lakes, or a plugin marketplace without demonstrated need.

## Phase 5 — Design project-owned contracts and boundaries

Define only the contracts required by the target:

### Source adapter

- A narrow interface for listing/opening/streaming source resources.
- Source-specific authentication, pagination, retries, quotas and errors stay in the adapter.
- The domain engine should not know about UI sessions, upload transport, web framework request objects, or vendor credential formats.

### Dataset/package metadata

Include applicable stable identity, version/snapshot, resource references, media types, measured size, integrity digest, schema/profile version, source, acquisition time, ownership/classification, license/terms, intended uses, transformations, validation and qualification report references.

Do not publish secrets, private local paths, personal data, or sensitive samples in the manifest.

### Domain profile

Define required fields/units/labels, chronology, entities, annotations, split strategy, accepted ranges, and the exact capabilities the dataset can support. Keep the profile versioned where changes affect reproducibility.

### Storage boundary

Separate source bytes, normalized/derived resources, metadata, results, and operational application data. Reuse existing storage abstractions where safe. Keep local storage as the baseline where the target is single-machine/self-hosted.

### Evaluation boundary

Bind evaluation to exact input snapshot, protocol, implementation/model version, configuration, runtime, seed where relevant, and results. Do not make an experiment runner silently fetch arbitrary external datasets or overwrite an immutable holdout.

Use Ports & Adapters, Pipeline, Strategy, Specification, Registry, State Machine, Immutable Artifact, Provenance/Lineage, and Tenant-scoped Resource only where each solves a real target requirement. A handful of functions and typed records may be better than a generic framework.

## Phase 6 — Qualification model

Never return only a global valid/invalid flag.

Produce separate reports:

1. **Inspection:** format, size, parseability, structural summary and safety findings.
2. **Technical validation:** conformance to the declared schema and technical rules.
3. **Capability qualification:** whether the dataset supports each named product workflow or claim.
4. **Evaluation fitness:** whether the input, labels, splits and protocol permit a specific comparison.

Use target-specific result states such as QUALIFIED, PARTIALLY_QUALIFIED, NOT_QUALIFIED, and UNKNOWN. Do not use these as a universal API enum unless the target needs one; the meaning and evidence must be documented.

For each capability report:
- required inputs and whether they exist;
- checks and rules applied;
- missingness/coverage/chronology/quality caveats;
- leakage, duplicates, sampling and representativeness concerns where relevant;
- what the dataset permits the user to do;
- what it cannot substantiate;
- next data or authorization needed.

Examples by modality:

- Retail/time series: sales history, calendar, grain, stock snapshots, PO/receipt semantics, supplier lead times, known-future covariates, censoring and temporal splits.
- Audio/speech: format, sample rate, channels, duration, language, transcript source, speaker/session identities, alignment, consent and speaker-disjoint splits.
- Sensors: timestamps/clock, units, sampling frequency, calibration, sensor/device/firmware/protocol identity, missing samples, fault states, privacy and consent.
- Network measurements: collection vantage, source and destination, route, interval, protocol, environment, aggregation, fixture identity, privacy minimization, and separation from customer telemetry.
- General analytics: keys, types, units, grain, timezone/currency, relationships, PII classification, row-level access and semantic mappings.

Do not invent domain requirements; verify them against target contracts and authoritative sources.

## Phase 7 — Security, rights and privacy review

Inspect the target security and threat model. Cover what applies:

- File and archive parser vulnerabilities, path traversal, decompression bombs, symlinks, oversized files and resource exhaustion.
- MIME/content-type mismatch and extension spoofing.
- Untrusted text and embedded prompt/tool instructions in documents, audio transcripts, metadata and data cells.
- Credential storage, outbound requests, SSRF, unsafe URL fetching and egress restrictions.
- Temporary-file cleanup on failure/cancellation.
- Tenant isolation for metadata, resources, derived data, caches, reports, histories and recovery.
- Consent, privacy, data minimization, lawful basis, license/terms, attribution and redistribution.
- Retention, deletion, legal hold and backups.
- Logging and telemetry minimization.

Default to private data. Do not put raw user data or sensitive sample rows in Issues, PRs, logs, CI artifacts, benchmark receipts or public docs. Use small synthetic fixtures for code tests, clearly labelled as synthetic. Do not treat synthetic data as performance ground truth.

For health, biometric, financial, employment, precise-location, children's, confidential or security-sensitive data, identify applicable legal/ethics/consent prerequisites; do not claim approval or authorize collection without evidence.

## Phase 8 — Versioning, provenance and evaluation

Choose the least complex mechanism that provides the required reproducibility:

- content digest for integrity and identity;
- immutable snapshot or frozen reference for evaluation inputs;
- parent/child package relation for derived resources;
- transformation/version/config record for processing;
- lineage from source through result;
- retention/deletion record appropriate to rights and policy.

A hash does not provide authorization or prove provenance. A mutable source reference does not provide reproducibility unless its version or snapshot is fixed.

Ensure tests demonstrate:
- identical bytes produce the expected identity/fingerprint;
- changed bytes/configuration invalidate the relevant snapshot/result;
- transforms are traceable;
- failed/cancelled imports clean up safely;
- qualification is capability-scoped;
- restricted/private data does not leak to logs or artifacts;
- cross-tenant access is rejected if tenancy exists;
- immutable evaluation inputs cannot be silently overwritten.

Run only repository-declared tests that are relevant and available. Never claim a test or local Docker journey was run if it was not.

## Phase 9 — Relationship to dataset sourcing research

When a required external source is not identified or access is uncertain:
- Keep source discovery and acquisition feasibility as a separate workstream; do not make product enablement depend on a particular external research procedure.
- Keep discoverability, technical retrieval, legal permission, and operational sustainability as separate gates.
- Use user-provided data as a product capability only when the user can lawfully provide it and the target has a safe intake path.
- Record public dataset or partner access as verified only after the actual source, sample/download/API and exact intended-use terms are inspected.
- Keep owner-only identity/signature/payment and third-party approval out of software implementation critical path unless an explicit product requirement makes them mandatory.

Do not make product architecture wait for a particular public dataset when the intake contract and useful core workflow can be implemented independently.

## Phase 10 — Issue decomposition and execution plan

Before creating Issues:
1. Search for current and relevant historical Issues, PRs, ADRs, code and tests.
2. Reuse canonical work. Do not create a second Issue for a deliverable already owned by an active PR or Issue.
3. Separate independent concerns: source adapter, intake safety, domain contract, qualification, storage/versioning, UX, security/tenancy, evaluation, docs and release preparation.
4. Create only actionable repository-local Issues with an actor, concrete change, testable acceptance criteria, verification, actual dependencies and clear completion boundary.
5. Never create an Issue in one repository to track another repository's implementation.
6. Distinguish product completion, release readiness, external acceptance and optional future work.
7. Follow exact target title, labels, milestone, branch and PR policies. Do not impose the source repository's policies on target repositories.

A suggested Issue should include:

- Outcome and target user.
- Current implementation/evidence and the exact gap.
- Included and excluded scope.
- Data/source contract and security/privacy constraints.
- Acceptance criteria.
- Verification commands or workflow and what they do not prove.
- Dependencies and who controls them.
- Whether it is required for product completion, release, or post-completion acceptance.

If the assessment finds no meaningful gap, create no Issue. Record the evidence supporting that conclusion.

## Phase 11 — ADR and documentation

Create or update a target-local ADR only for material architecture decisions or where target policy requires one. The ADR must compare the existing approach with at least one viable simpler alternative. It must state adoption level, contracts, domain extensions, storage, privacy/security, lifecycle, provenance, qualification, evaluation and migration triggers.

Update architecture docs, onboarding guide, schema/profile docs, data cards or contributor guidance only where necessary. Never create a generic status ledger solely to narrate the work. GitHub Issues/PRs/commits and the target's existing work ledger remain authoritative.

Document:
- who can provide data and how;
- supported source/format/size limits;
- whether data stays local or where it is stored;
- how to inspect, validate, qualify, snapshot, run and remove it;
- what happens on failure;
- supported and unsupported capabilities;
- examples that are synthetic or real and their rights/evidence status.

## Phase 12 — Verification and acceptance matrix

Tailor the matrix to the feature:

| Area | Minimum proof |
|---|---|
| Input limits | Accepted boundary and rejected oversized/malformed cases |
| Parser safety | No traversal/unsafe extraction; bounded resource use |
| Schema validation | Missing/wrong/extra fields and version mismatch cases |
| Qualification | Capability-specific pass/partial/fail/unknown examples |
| Provenance | Source, digest, schema/profile and transformation linkage |
| Snapshot | Reproducible reference; mutation detected |
| Privacy | No raw sensitive data in logs, Issues, CI artifacts or telemetry |
| Tenancy | Cross-tenant read/write/delete denied where applicable |
| Retention | Documented lifecycle and verified deletion behavior where required |
| Evaluation | Exact input snapshot/protocol/config/model and honest evidence class |
| Self-hosting | Clean local path without optional paid/hosted dependency |
| UX/docs | User can understand input requirements, limitations and next action |

A mock, fixture, local simulator, or unit test proves only the boundary it actually exercises. Keep live provider, production, physical-device, research ethics and human-subject acceptance distinct.

## Phase 13 — Report and handoff

Produce a concise target-specific result containing:

1. Product workflow and data dependency classification.
2. Existing capabilities reused and canonical Issues/PRs.
3. Adoption level selected and why.
4. Chosen data boundary, contracts, lifecycle and storage design.
5. Domain qualification and evidence boundaries.
6. Security/privacy/licensing/tenancy decisions and unknowns.
7. ADR and docs created or updated.
8. New Issues created, reused, or deliberately not created.
9. Exact paths, branch, commit and PR where implemented.
10. Tests and exact-head CI actually verified.
11. Product-completion blockers versus release, external acceptance and deferred work.
12. The next unblocked implementation slice.

Never call the product BYOD-ready because an RFC or Issue exists. Distinguish proposed, implemented, tested, CI-verified, merged, integrated, released and externally accepted.

## Anti-patterns

Do not:
- Build a central shared platform before several products demonstrate the same operational need.
- Create a universal data schema that erases domain semantics.
- Add a new CSV/Parquet/audio loader that duplicates current support.
- Equate successful parsing with fitness for a workflow.
- Accept one dataset for every capability or every performance claim.
- Require public redistribution of private data.
- Upload raw data to CI or GitHub to simplify tests.
- Replace human gold data, real-world observations, HIL, or consent with synthetic fixtures.
- Introduce a database server, message broker, workflow engine, or Kubernetes without demonstrated scale needs.
- Leave owner-only legal, payment, account, credential, or physical actions as generic development blockers.
- Close an Issue as complete because documentation or a plan was written.


## Phase 14 — Apply the four-layer architecture without turning it into four mandatory services

Map the target's actual components to these logical responsibilities. They may be modules, functions, CLI steps, jobs, or services; do not force four deployable components.

| Logical layer | Responsibility | Questions to resolve |
|---|---|---|
| 1. Data Intake & Quarantine | Accept authorized sources, enforce bounds, isolate untrusted input, capture source/provenance metadata | Who may submit it? Which adapters exist? What is quarantined? How are failures and cleanup handled? |
| 2. Data Package & Registry | Give datasets/resources stable identity, version/snapshot, metadata, ownership/classification, integrity, and lifecycle state | What is the smallest durable package contract? Where is metadata stored? What is immutable? |
| 3. Data Engineering Pipeline | Inspect, profile, validate, qualify, transform, and produce traceable derived artifacts | Which checks are generic technical checks and which are domain-specific? Which transformations are deterministic and versioned? |
| 4. Domain Engine & Evaluation | Consume qualified/snapshotted inputs, execute product workflows, and evaluate outputs against an explicit protocol | What exact capability is being exercised? What input/model/config/protocol produced the result? What does the result prove? |

The data flow is:

`authorized source → intake/quarantine → inspect → validate → capability qualification → immutable snapshot (when needed) → domain workflow → evaluation/result`

A target may start at Level 0 and implement only a direct input and a narrow validation boundary. Add package registry, pipeline orchestration, or distributed services only when the actual workflow requires them. Keep domain processing out of generic intake code and generic parsing out of the domain engine.

## Phase 15 — Implement the lifecycle as explicit, target-owned transitions

Use the lifecycle vocabulary from the RFC as a conceptual model:

1. **Registered** — identity and minimum source metadata exist.
2. **Quarantined** — untrusted input is isolated and not yet consumable.
3. **Inspected** — format, structure, size, and safety have been examined.
4. **Validated** — technical/domain contract checks pass to the declared level.
5. **Qualified** — the dataset is fit for a named capability under a versioned profile.
6. **Snapshotted** — an immutable or otherwise reproducible input reference is recorded where required.
7. **Evaluated** — a product run or evaluation has consumed that exact input reference and emitted traceable results.

Do not force a persistent state machine if a simple local workflow does not need one. If lifecycle states are persisted, define allowed transitions, terminal/rejection states, retry behavior, idempotency, cancellation, cleanup, and who may trigger each transition. A rejected or partially qualified dataset must not be silently promoted. A validation result must not imply qualification; qualification must not imply evaluation; evaluation must not imply independent real-world acceptance.

## Phase 16 — Choose patterns by the property they provide

Use this mapping during design review. Patterns are options, not a checklist:

| Pattern | Use when | Avoid when |
|---|---|---|
| Ports & Adapters | Multiple source/storage interfaces must remain outside domain logic | One stable local input has no realistic adapter variation |
| Pipeline | Processing has ordered, independently testable stages | A direct function is clearer and sufficient |
| Strategy | Real alternative parsers, validators, splitters, or transforms exist | There is only one implementation and no extension need |
| Specification | Named capability rules need composition and explainable outcomes | A small explicit validation function is enough |
| Registry | Supported profiles, adapters, datasets, or snapshots need discovery | A static mapping or directory is sufficient |
| State Machine | Lifecycle transitions, retries, or authorization need enforcement | The workflow is linear and stateless |
| Immutable Artifacts / Content Addressing | Reproducibility, deduplication, or integrity needs stable identity | A mutable local working file is adequate and no replay is claimed |
| Provenance / Lineage | Results must be traced to source and transformations | The workflow is ephemeral and no audit/reproduction claim is made |
| Tenant Isolation | Multiple users/organizations share a process or storage boundary | The product is truly single-user; do not invent tenancy |

For every selected pattern, name the concrete invariant it enforces and the test that proves it. Do not adopt a pattern merely because it appears in the table.

## Phase 17 — Execute the repository change, not only the architecture proposal

Select the execution mode from the user's explicit request:

- **Assess:** inspect and report the existing architecture and gaps; do not write files or create Issues unless requested.
- **Plan:** create/update ADR, roadmap, and actionable Issues; do not claim product implementation.
- **Implement:** modify the target code/docs/tests in the approved scope, run repository-declared checks, and prepare a PR.
- **Complete / merge:** continue through exact-head verification and merge only under target policy and the user's authorization.

When implementation is requested:

1. Read target instructions and current default-branch state. Discover existing branches, Issues, PRs, and active work before choosing a branch.
2. Reuse an existing canonical Issue and issue-linked branch when they own the work. Do not create a duplicate architecture or implementation Issue.
3. Create a coherent issue-linked branch from the current default branch. Never push directly to the default branch, force-push, or bypass protections.
4. Implement the smallest complete user journey, including failure paths and documentation. Do not substitute an RFC, mock, placeholder, or TODO for the requested product capability.
5. Add synthetic fixtures only where safe and appropriate. Never place private/user data in source control or CI.
6. Run targeted tests first, then the target's required full checks. Record exact commands, outputs, commit SHA, and what was not exercised.
7. Open/update a PR with scope, decisions, acceptance criteria, verification, limitations, and related Issue references.
8. Inspect the complete diff, exact PR head, reviews, conflicts, and exact-head checks. If the user asked to merge, call the merge operation with the fetched expected head SHA and an allowed merge method; GitHub's enforcement is authoritative.
9. Verify the merged PR and default-branch contents. Close the Issue only when its acceptance criteria are actually met.

If the connector cannot expose a check listing, do not claim checks passed. Do not treat an empty auxiliary status response as proof that GitHub cannot merge; for an explicitly authorized merge, use the guarded merge API and respect its result. Never weaken a required check, branch rule, evidence threshold, or independent approval requirement to force completion.

## Phase 18 — New-repository onboarding procedure

When the target is a new repository or a new product whose data architecture has not yet been established, run this sequence in order. Use the companion [adoption-plan template](./ADOPTION-PLAN-TEMPLATE.md) when a persistent plan is justified; do not create one for a small change that is already clear from the target's ADR and Issues:

1. **Product and data dependency statement:** identify the user, workflow, data modality, operational context, and why the product needs data. State the smallest useful workflow that can work with user-owned data.
2. **Repository reconnaissance:** read AGENTS/README, project structure, architecture, build/runtime, security policy, deployment files, tests, and CI. If the repository is new, record which foundations are absent rather than assuming them.
3. **Data-source and rights map:** classify user-owned, public/research, partner, synthetic, live operational, and maintainer-provided sources. Record authorization, intended use, license/terms, privacy class, retention, and deletion needs.
4. **Existing-capability inventory:** inspect real code for adapters, parsers, schemas, validators, storage, registries, fingerprints, evaluation, and deployment. Mark each as implemented/tested/CI-verified/externally accepted/planned.
5. **Adoption level and boundary:** select Level 0–3, justify it, map the four logical layers, and state migration triggers. Do not select Level 2/3 by default.
6. **Domain contract:** define modality-specific schema/profile and capability qualification. Preserve semantics and distinguish technical validity, domain fitness, evaluation fitness, and external evidence.
7. **Security and operations:** define quarantine, size/resource limits, parser isolation, access/tenant boundary where applicable, secrets/egress, private storage, backups, retention, deletion, and safe observability.
8. **Reproducibility and evaluation:** specify identity/fingerprint, immutable snapshot needs, transformation lineage, exact run configuration, result provenance, and evaluation protocol.
9. **Self-hosted product path:** identify a clean local installation and data onboarding journey. Prefer a documented Docker/Compose or prebuilt-image path when it fits the target; do not require users to install project dependencies on the workstation merely to try the product. Hosted services remain optional unless explicitly required.
10. **Architecture decision and roadmap:** create a concise target-local ADR only for material decisions; update the existing roadmap/work ledger; create task-level Issues only for verified gaps and actual dependencies.
11. **Vertical implementation slices:** deliver one useful end-to-end workflow at a time: intake → validation/qualification → domain use → result/provenance → removal/retention. Avoid building empty layers or infrastructure without a consumer.
12. **Acceptance and handoff:** test the user journey on a clean environment with synthetic fixtures or authorized test data, verify security/failure paths, exact-head CI, and documented limitations. Separate software readiness from external, scientific, physical, and customer acceptance.

The new-repository deliverables are not a mandatory set of files. Produce only what the target's governance and product complexity justify. At minimum, the repository must have an explicit supported input boundary, a useful data-consuming workflow, a way to understand validation/qualification outcomes, privacy/rights handling, reproducible result context where needed, and a tested self-hosted onboarding path appropriate to its maturity.

## Phase 19 — Domain adaptation patterns from portfolio pilots

Use the following as examples of boundary preservation, not as implementation templates to copy:

- **Forecasting / business time series:** qualify sales history separately from inventory, stockout, purchase-order, supplier lead-time, and replenishment capabilities. Keep observed retail/inventory evidence and global calibration claims independent from a customer's ability to import data.
- **Audio / speech:** keep local user corpora distinct from public benchmarks, human-gold annotations, and natural-conversation evidence. Keep raw audio/transcripts private and network/provider egress disabled by default unless explicitly opted in.
- **Network / delivery measurements:** imported measurements may support descriptive baselines only. They do not prove retry semantics, idempotency, failover, durability, capacity, or production SLOs.
- **Health-adjacent sensors:** apply the target's privacy, consent, ethics, and rights gates before human-subject data. Synthetic or non-human replay is software evidence only, not physiological, clinical, safety, HIL, or scientific validation.
- **Enterprise analytics:** separate local catalog import and technical queryability from semantic correctness, decision evidence, authentication, browser-session security, tenant isolation, and multi-replica guarantees.

Never copy a pilot's schema, package format, database, or runtime into another product without a separate domain decision.

## Phase 20 — Operational completion gate

Before reporting a repository as data-enabled, verify each applicable item with evidence:

- [ ] An authorized user can identify and provide a supported data source using documented steps.
- [ ] Intake has explicit bounds, error handling, and safe cleanup; untrusted input is not consumed prematurely.
- [ ] Source identity, rights/classification, and relevant provenance are recorded.
- [ ] Technical inspection/validation is distinct from capability qualification.
- [ ] Qualification names the exact product capability and explains partial/unknown/rejected outcomes.
- [ ] The domain engine consumes the qualified input through a clear boundary.
- [ ] Results are linked to the exact input version, relevant transformations, model/algorithm, configuration, and evaluation protocol.
- [ ] User data remains private by default and is absent from GitHub, CI, logs, telemetry, and public artifacts unless a reviewed explicit workflow allows otherwise.
- [ ] Retention and deletion behavior are defined and tested where applicable.
- [ ] A clean local/self-hosted install and first-use workflow is tested without mandatory paid services or maintainer datasets.
- [ ] Failure, cancellation, limits, and security cases are tested.
- [ ] Independent benchmark, scientific, safety, physical, and customer acceptance gates remain explicit and are not inferred from import success.

Mark each item **not applicable** only with a short reason. Report the product's exact maturity state: proposed, implemented, tested, CI-verified, merged, released, or externally accepted. Never collapse these states into a single "done" label.

## Consumer customization

Before applying this Skill to a target repository, check for `agent-customizations/skills/data-enablement.md` at that target's repository root. If it exists, read it as an additive, target-specific extension. The canonical Bootstrap Skill remains the base contract. The extension may add product context, narrow scope, name local paths or commands, specify implementation preferences, and add acceptance criteria. It must not weaken canonical safety, privacy, security, authorization, evidence integrity, or target-local governance. On conflict, preserve the stronger control and report the conflict; do not edit the canonical Skill copy. Change this reusable procedure through a reviewed Bootstrap change; customize one consumer through its repository-owned extension file. Never put secrets in the extension.
