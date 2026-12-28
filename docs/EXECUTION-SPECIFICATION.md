# Project Execution Specification

> Status: DRAFT — this is the current product and engineering contract, not evidence of production readiness.
> Specification version: 1.0
> Last reviewed: 2026-12-28
> Product owner: OPEN
> Primary industry: Cross-industry developer tooling / platform engineering
> Product type: GitHub-native repository template and workflow toolkit

## 1. Executive Summary

- **Product:** GitHub Repository Bootstrap.
- **Problem:** A repository template solves initial setup but does not safely maintain shared engineering standards over time. Blind synchronization can overwrite destination work; centralized fleet services can make otherwise independent repositories operationally dependent; agent work can be lost across crashes and concurrent sessions.
- **Target outcome:** Let an individual maintainer or engineering team initialize a new repository, adopt an existing repository, receive deliberate updates to explicitly Bootstrap-managed files, and recover in-progress agent work using GitHub-native state while retaining destination ownership.
- **Current stage:** Core template, adoption, update, policy, and repository-native recovery capabilities are implemented. Bootstrap v1.2.2 is published as an immutable source release. The v1.2.2 publication record captures exact tag, artifact, Gateway qualification, and remote digest evidence. Gateway PR [#18668](https://github.com/mojtaba-arvin/github-agent-gateway/pull/18668) is merged and advances the GH-021 Template Update and self-adoption source pins to the exact v1.2.2 release commit. Consumer Preview/Apply and full-scope rollout remain separate and open in Gateway Issue [#17441](https://github.com/mojtaba-arvin/github-agent-gateway/issues/17441). The repository's self-adoption provenance still records the completed v1.1.5 cycle; this release record does not claim a v1.2.2 self-adoption run.
- **Evidence:** [README](../README.md), [project positioning](project-positioning.md), accepted architecture documents in docs/architecture/, [v1.2.2 publication record](releases/v1.2.2.md), Gateway PR #18668, Bootstrap release PR #1202, repository CI and Task-v1 evidence.
- **Evidence boundary:** CI and a published release establish reproducible source behavior and distribution, not market validation, customer adoption, production readiness, or a fleet-scale capacity guarantee.

## 2. Problem, Users, and Customers

### 2.1 Problem statement

Independent GitHub repositories often repeat baseline configuration, policies, workflows, and agent guidance. Copying a template creates initial consistency but not a safe update lifecycle. A broad sync can overwrite project-specific files or stronger local controls. A mandatory central service can add a new availability, credential, and ownership dependency. Agent work can also become difficult to resume after context loss or concurrent execution.

Bootstrap addresses these problems with explicit path ownership, immutable source revisions, deterministic Preview/Apply plans, destination-owned pull requests, and a minimal repository-local recovery index.

### 2.2 Customer, buyer, decision-maker, operator, and end-user roles

| Role | Current evidence-based description | Status |
|---|---|---|
| Maintainer / operator | Individual repository owner, senior engineer, tech lead, or platform/developer-experience engineer maintaining one or more GitHub repositories | Intended user; external validation OPEN |
| Technical decision-maker | Repository owner or engineering/platform lead who selects template policies and optional Gateway integration | Intended role; buying authority OPEN |
| End-user | Developers and repository-aware coding agents that consume the baseline and resume Issue-linked work | Intended role; usage evidence OPEN |
| Buyer / budget owner | Not established by repository evidence | OPEN |
| Support / product owner | Not formally assigned in this repository | OPEN |

The product is designed to support Personal-owned repositories and organization-owned repositories. It does not assume that a customer has a separate platform team or organization.

### 2.3 Current workflow and alternatives

Current alternatives include copying template files manually, maintaining local scripts, using generic dependency/update bots, or operating a centralized repository fleet service. These alternatives are not evaluated here as a competitive benchmark. Bootstrap's explicit boundary is narrower: safe shared repository-baseline maintenance and repository-native agent-work recovery.

### 2.4 Evidence of need and validation status

The repository contains accepted architecture decisions for template maintenance, existing-repository adoption, independent component ownership, skill customization, and pending-work recovery. These establish the intended problem and engineering design. They do not prove external customer demand, willingness to pay, retention, or measurable time savings. No customer interviews, adoption cohort study, or commercial validation is claimed.

### 2.5 Assumptions and open questions

- **ASSUMPTION:** GitHub repositories, Issues, pull requests, Actions, and GitHub Apps are acceptable primary product surfaces for the intended users.
- **ASSUMPTION:** Reviewable destination PRs are preferable to direct default-branch writes for shared baseline changes.
- **OPEN:** Which user segment has the strongest validated need and should be prioritized?
- **OPEN:** What adoption, update-frequency, and time-to-merge baselines should be measured?
- **OPEN:** Is a commercial support or hosted offering desirable? The current product does not require one.

## 3. Product Definition and Value

### 3.1 Product category and form

A reusable GitHub repository template, public engineering-policy and Agent Skill catalog, repository-owned workflows/scripts, manifest and compatibility contracts, and optional Gateway-backed orchestration.

### 3.2 Value proposition and differentiators

- Reuse a consistent engineering baseline without making every repository identical.
- Adopt an existing repository without recreating it or silently replacing its project architecture.
- Update only files explicitly classified as `bootstrap-managed`.
- Pin source and destination state to immutable commit SHAs and bind Apply to a deterministic plan digest.
- Preserve destination CI, reviews, branch protection, and merge authority.
- Recover existing agent work through one compact repository-owned Issue rather than an external database or agent manager.

These are product design claims. Quantified productivity improvement and market differentiation remain unvalidated.

### 3.3 Why this product instead of existing alternatives

Bootstrap is intentionally not a general-purpose fleet manager or complete Internal Developer Platform. It packages repository-level capabilities and a safe update path. It avoids blind directory synchronization and does not require a live central service for a destination to build or operate its own application.

### 3.4 Delivery and deployment model

- Open-source source distribution under the MIT License.
- GitHub template creation for new repositories.
- GitHub Actions workflows and Python scripts execute repository-owned operations.
- An optional configured GitHub Agent Gateway can qualify identity/permissions and orchestrate bounded cross-repository operations.
- Each destination remains independently buildable and maintainable if Bootstrap or Gateway is unavailable.
- No hosted database, external state server, or mandatory SaaS runtime is part of the current product.

### 3.5 Business / sustainability model

The repository is MIT-licensed. Commercial sustainability, paid support, sponsorship, hosted services, and enterprise packaging are **OPEN**; no revenue or commercial adoption is claimed.

## 4. Scope and Boundaries

### 4.1 In scope

1. **Initialize:** materialize the template into a new repository and propose destination-specific initialization through a reviewable PR.
2. **Adopt:** inspect a bounded set of paths in an existing repository, classify ownership, create a schema-v2 manifest, and propose additive Bootstrap capabilities through a PR.
3. **Update:** compare explicitly Bootstrap-managed paths from an immutable source commit against one immutable destination base, then propose eligible changes through a destination PR.
4. **Automatic rollout orchestration:** discover enrolled repositories through the configured Gateway App installation and run the same target-scoped Preview/Apply contract as a bounded full-scope workflow.
5. **Repository-native agent recovery:** maintain a compact Pending Work index in one dedicated open Issue, with one destination-owned canonical writer.
6. **Task-v1:** provide bounded repository-owned task execution under a read-only policy and allowlisted task contract.
7. **Public engineering contracts:** maintain versioned policies, schemas, compatibility metadata, and reusable Agent Skills.
8. **Release engineering:** publish immutable source releases, machine-readable manifests, distribution archives, checksums, and post-publication evidence.

### 4.2 Explicitly out of scope

- Application business logic or ownership of destination application files.
- A general repository fleet manager, hosted control plane, dashboard, or autonomous agent runtime.
- A mandatory Gateway dependency for destination builds or application runtime.
- Direct writes to destination default branches, force-pushes, branch-protection bypass, or silent conflict resolution.
- Installing a GitHub App, granting permissions, provisioning credentials, or enrolling trusted actors without the destination's authorized process.
- Copying or managing destination secrets, private keys, application data, or unrelated repository settings.
- General infrastructure/GitOps reconciliation outside the declared Bootstrap-managed file set.
- Claims of regulatory compliance, production readiness, market leadership, or 150-repository capacity without evidence.

### 4.3 Initial usable release boundary

A usable deployment can create or adopt a repository, establish a valid manifest and ownership map, run a deterministic Preview/Apply update that produces a destination PR, and recover known Issue-linked work from the repository-owned index. The current stable source release is Bootstrap v1.2.2. Gateway GH-021 source pins for v1.2.2 are merged through PR #18668; consumer Preview/Apply and full-scope rollout remain separate work tracked by Gateway Issue #17441. The repository's last verified self-adoption provenance is v1.1.5.

### 4.4 Future extensions (not release commitments)

- Better event-driven release notifications while retaining scheduled reconciliation as recovery.
- Additional explicitly registered manifest migrations and compatibility pairs.
- More complete operational metrics for adoption, update outcomes, and conflict reasons.
- Validated scale and enterprise deployment profiles.
- Improved rollback and support procedures based on operational evidence.

Each extension requires a bounded Issue, compatibility analysis, and acceptance evidence before it becomes a commitment.

## 5. Use Cases and User Workflows

### UC-01 — Initialize a new repository

- **Actor:** Repository owner or authorized maintainer.
- **Trigger:** A new repository is created from the GitHub template.
- **Preconditions:** Destination identity is resolved; required App installation and permissions are available for the selected initialization path.
- **Normal flow:** Gateway verifies the initiating administrator; the destination-owned initialization workflow runs at an exact source/default-branch SHA; the operation creates a destination PR; exact PR head and file contents are read back.
- **Alternate/error flows:** Missing permissions, stale base, invalid manifest, or conflicting destination state fail closed with a reason; no direct default-branch write is used.
- **Result:** A reviewable initialization PR and destination-specific manifest/policy state.
- **Measurable outcome:** Exact PR head and expected file digests are verified before success is claimed.

### UC-02 — Adopt an existing repository

- **Actor:** Repository owner or authorized maintainer.
- **Trigger:** An existing repository wants Bootstrap capabilities without recreation.
- **Preconditions:** One immutable destination base and one approved Bootstrap source commit are available.
- **Normal flow:** Read a bounded set of repository paths; classify each path as Bootstrap-managed, repository-owned, owner-managed, or externally-managed; generate a deterministic manifest-v2 plan; create one issue-linked branch and PR; read back the exact result.
- **Alternate/error flows:** Ambiguous ownership, incompatible schema, local conflicts, inaccessible source, or stale destination base stop the operation without overwriting local content.
- **Result:** A reviewable adoption PR; destination remains independently usable.
- **Measurable outcome:** All changed paths, modes, and digests match the planned result.

### UC-03 — Update shared Bootstrap-managed files

- **Actor:** Authorized maintainer or Gateway-owned rollout coordinator.
- **Trigger:** A new compatible Bootstrap release or an explicitly selected source revision is available.
- **Preconditions:** Valid manifest, supported compatibility pair, immutable source commit, destination base SHA, and required target permissions.
- **Normal flow:** Preview reads source and destination state; Apply is bound to the exact READY plan digest, destination base, and idempotency key; a destination PR is created; destination CI/review policy remains enforced; the PR is read back and reconciled to a terminal outcome.
- **Alternate/error flows:** Local drift, untracked destination collision, unsupported schema, permission failure, stale base, or ambiguous plan is deferred/blocked with structured reason codes. User-managed content is never silently discarded.
- **Result:** A verified destination PR, optional policy-qualified Auto-merge, or a reasoned deferred result.
- **Measurable outcome:** No direct default-branch writes; every successful PR has exact-head and path-level read-back evidence.

### UC-04 — Recover agent work

- **Actor:** Repository-aware coding agent.
- **Trigger:** A new agent session, context loss, crash, or concurrent work attempt.
- **Preconditions:** The destination-owned Pending Work workflow and reserved state Issue are installed.
- **Normal flow:** Read the exact reserved Issue; inspect linked branches/PRs; reuse the canonical `<type>/issue-N` claim; continue the existing work rather than creating duplicate execution artifacts.
- **Alternate/error flows:** Incomplete collection coverage or ambiguous Issue/branch/PR relationships remain unknown/ambiguous; agents inspect live state and do not infer absence.
- **Result:** Deterministic recovery context owned by the destination repository.
- **Measurable outcome:** Duplicate branch/PR creation is reduced without introducing an external state store. Baseline and target are OPEN.

### UC-05 — Run a bounded Task-v1 task

- **Actor:** Authenticated repository actor.
- **Trigger:** An allowed task request references an exact repository commit.
- **Preconditions:** Task type and actor satisfy the repository-owned policy; task script is allowlisted.
- **Normal flow:** The workflow validates the request, checks out the exact ref, executes the bounded script, and reports evidence without granting arbitrary shell or repository write authority.
- **Alternate/error flows:** Untrusted actor, invalid schema, disallowed task type, or stale ref fails closed.
- **Result:** Reproducible task evidence associated with an exact SHA.
- **Measurable outcome:** Test/task result can be reproduced from the recorded ref and workflow run.

## 6. Functional Requirements

| ID | Requirement / user outcome | Priority | Acceptance criteria | Evidence / status |
|---|---|---|---|---|
| FR-001 | Initialize a new repository without direct default-branch mutation | P0 | Destination-specific initialization PR; exact-head and content read-back | Initialization workflows and tests; IMPLEMENTED |
| FR-002 | Adopt an existing repository without replacing project-owned content | P0 | Bounded inventory, explicit ownership, deterministic manifest, reviewable PR | Adoption architecture and program #149; IMPLEMENTED |
| FR-003 | Update only explicitly Bootstrap-managed files from an immutable source | P0 | Source SHA, destination SHA, plan digest, idempotency, PR and path read-back | Template updater and maintenance architecture; IMPLEMENTED |
| FR-004 | Orchestrate enrolled consumer updates without per-repository operator dispatch | P0 | One full-scope Gateway operation coordinates target-scoped Preview/Apply; all consumers have terminal outcomes or reasoned deferrals | Automatic rollout policy; Bootstrap implementation VERIFIED, full-scope consumer rollout IN PROGRESS in Gateway Issue #17441 |
| FR-005 | Preserve local ownership and drift | P0 | Only `bootstrap-managed` paths are writable; local drift/conflicts are not silently overwritten | Component ownership and updater tests; IMPLEMENTED |
| FR-006 | Recover agent work from one repository-owned state index | P0 | One reserved open Issue, one canonical writer, deterministic claims, conservative unknown states | Pending Work architecture and schema-v2 tests; IMPLEMENTED |
| FR-007 | Execute bounded repository tasks under Task-v1 policy | P0 | Allowlisted task types, trusted actor validation, exact ref, read-only repository permission | Task-v1 run [#52342402326](https://github.com/mojtaba-arvin/github-repository-bootstrap/actions/runs/52342402326), 818 tests on main SHA 2a4f666e054a3973f2c461c8621ea45b2e12068e; VERIFIED for that exact run |
| FR-008 | Publish discoverable policies and reusable Agent Skills | P1 | Catalog matches canonical Skills; consumer customizations remain repository-owned | Skill catalog and customization contract; IMPLEMENTED |
| FR-009 | Publish immutable, verifiable releases | P0 | Immutable tag/Release, distribution artifact, asset checksums, compatibility descriptor, post-publication record | Bootstrap v1.2.2 record and Gateway GH-008 #18655 remote digest read-back; VERIFIED for v1.2.2 publication |
| FR-010 | Keep Gateway and Bootstrap independently versioned and owned | P0 | Gateway paths remain externally-managed; Bootstrap updates do not overwrite Gateway files | Component ownership ADR; IMPLEMENTED |

## 7. Non-Functional Requirements

| ID | Quality attribute | Target / threshold | Measurement method | Status |
|---|---|---|---|---|
| NFR-001 | Ownership safety | Zero silent overwrite of repository-owned, owner-managed, or externally-managed content | Path ownership tests, conflict tests, destination PR read-back | IMPLEMENTED |
| NFR-002 | Default-branch safety | Zero direct default-branch writes by Initialize/Adopt/Update Apply | Workflow/API audit and policy tests | IMPLEMENTED |
| NFR-003 | Reproducibility | Every plan binds one full source SHA, one destination base SHA, and one plan digest | Contract tests and read-back | IMPLEMENTED |
| NFR-004 | Retry safety | Retry only bounded idempotent GET operations; never automatically replay ambiguous mutations | Unit tests and Gateway API client policy | IMPLEMENTED |
| NFR-005 | Privacy | Do not copy application data/secrets; rollout summaries expose reason counts, not consumer identities or raw file paths | Data-flow review and sanitized log tests | IMPLEMENTED |
| NFR-006 | Reliability / availability | No product SLA established; destinations remain independently buildable if Gateway is unavailable | Architecture review and failure-path tests | OPEN target; design implemented |
| NFR-007 | Scale | No validated repository-count or throughput target | Controlled benchmark with representative App installation and CI limits | OPEN; the latest recorded full-scope inventory enumerated 30 eligible consumers, which is inventory evidence, not capacity evidence |
| NFR-008 | Accessibility / localization | GitHub-native UI and English documentation; formal accessibility/localization targets not established | Documentation and UI review | OPEN |

## 8. Domain Rules and Edge Cases

- A path is writable only when the destination manifest declares `owner == "bootstrap-managed"`.
- `repository-owned`, `owner-managed`, and `externally-managed` content remains outside Bootstrap's write authority.
- Presence in the source template does not grant ownership. Existing customized content is not silently adopted or overwritten.
- A modified Bootstrap-managed file is a conflict unless a supported, versioned reconciliation rule proves that edits are disjoint and the merge base is SHA-256 verified.
- Every plan uses one immutable source commit and one destination base commit. Apply must match the Preview digest and base exactly.
- Retries reuse only a matching idempotency identity. Mutation requests are not automatically replayed after ambiguous outcomes.
- Unsupported schemas, future schemas, unknown compatibility pairs, incomplete inventory, and ambiguous relationships fail closed.
- The Pending Work Issue is machine-owned state, not a human task tracker. Agents do not edit its title, label, or body.
- The Pending Work snapshot is eventually consistent, not a transactional event ledger. Incomplete collection coverage never proves that work is absent.
- Scheduled reconciliation repairs missed events; it does not weaken source, destination, or permission checks.
- Auto-merge is allowed only when destination policy permits it and GitHub continues enforcing all required checks, reviews, and branch protections.
- Human review is reserved for genuine ownership ambiguity, destructive conflicts, or decisions that cannot be inferred safely from repository evidence.

## 9. Data and Information Contracts

### 9.1 Data sources, owners, and permitted purposes

| Data | Source / owner | Permitted purpose | Explicit exclusion |
|---|---|---|---|
| Repository identity, default branch, refs, commits | GitHub API / destination repository | Resolve immutable observations and PR targets | No application data enumeration |
| Manifest and declared file digests | Destination repository | Determine ownership and compatibility | No implicit ownership inference |
| Bootstrap source files and release metadata | Bootstrap repository | Build deterministic source plans and release records | No secret material |
| Issues, PRs, branches, workflow run IDs | Destination GitHub repository | Pending Work recovery and execution evidence | No copying of Issue bodies/titles into the minimal state index unless explicitly required by schema |
| App installation identity and permission results | GitHub App / Gateway | Verify authorized cross-repository operations | No App tokens copied into repository files |

### 9.2 Entities and identifiers

- Repository identity: owner/repository and GitHub repository ID.
- Immutable source and destination revisions: full lowercase 40-character commit SHA.
- Manifest: schema-v2 JSON with explicit path ownership and content digests.
- Template update plan: deterministic plan digest bound to source SHA and destination base SHA.
- Task request: versioned Task-v1 contract.
- Gateway request: `gateway-request:v1` with allowlisted operation and target.
- Pending Work state: schema-v2 snapshot keyed by repository and Issue number.

### 9.3 Versioned interfaces

The repository maintains versioned manifest, compatibility, task, Gateway request, and Pending Work contracts. A schema or component compatibility change requires an explicit migration path, tests, and a compatibility decision. Unknown future contracts fail closed.

### 9.4 Data quality, retention, and deletion

GitHub is the system of record for repository contents, Issues, PRs, refs, and Actions evidence. Bootstrap does not operate a separate database. Destination owners remain responsible for their GitHub retention, backup, export, and deletion settings. No product-level retention SLA is established.

### 9.5 Sensitive data classification

Repository metadata and public source files are used for the declared workflow. Secrets, tokens, private keys, application datasets, customer records, and unrelated private repository content are outside the product's copy/update scope. Gateway tokens remain short-lived and scoped to the target operation; they are not stored in Bootstrap files.

## 10. Architecture and Technical Decisions

### 10.1 Context and component boundaries

1. **Bootstrap source repository:** owns the template, public policy/Skill sources, manifest schema, compatibility matrix, source release, and deterministic updater/adoption code.
2. **Gateway (optional):** verifies actor and App installation permissions, qualifies exact source revisions, dispatches allowlisted workflows, and orchestrates full-scope rollout.
3. **Destination repository:** owns application code, project documentation, local configuration, CI, settings, credentials, final review, and merge decisions.

A destination does not require a live Bootstrap or Gateway dependency to build or operate its application.

### 10.2 Architecture description

- Initialize and Adopt create destination-owned PRs.
- Update reads the source at one immutable Bootstrap commit and the destination at one immutable base SHA, constructs a deterministic plan, and creates a PR on an issue-linked branch.
- Gateway orchestrates enrolled consumers using the same target-scoped Preview/Apply contract; it does not bypass destination policy.
- Pending Work uses one reserved open Issue and one destination-owned Actions workflow as canonical writer. The writer rebuilds the snapshot from live GitHub state rather than replaying event deltas.
- Task-v1 provides bounded repository-owned tasks under a read-only policy.
- Releases are immutable and include machine-readable compatibility and distribution evidence.

### 10.3 Technology choices and rationale

- **GitHub repository template:** native distribution and independent repository history.
- **GitHub Actions:** destination-owned workflow execution and PR checks.
- **GitHub Issues and PRs:** review, work tracking, and minimal recovery references.
- **GitHub App:** narrowly scoped cross-repository identity and orchestration where configured.
- **Python and standard-library tooling:** deterministic repository scripts without requiring a hosted service.
- **JSON/YAML and Git commit/tree APIs:** explicit contracts and immutable content observations.

### 10.4 Alternatives and trade-offs

- Blind directory synchronization was rejected because it can overwrite local work.
- A mandatory central database or fleet service was rejected because it creates operational coupling and new credentials/state ownership.
- Per-repository manual orchestration was rejected for enrolled compatible updates; one full-scope Gateway operation coordinates target-specific plans.
- Direct default-branch mutation was rejected in favor of destination PR governance.
- Automatic deletion of stale or orphaned branches was rejected unless complete live evidence and the guarded Gateway lifecycle operation prove that no useful work remains.

### 10.5 Interfaces and contracts

See the manifest schema, component compatibility matrix, Task-v1 contract, Gateway request schema, Pending Work schema-v2, and the architecture documents linked below. Each contract is versioned and tested.

### 10.6 External dependencies and fallback behavior

GitHub APIs, Actions scheduling/runners, GitHub App installation/permissions, and the optional Gateway repository are external dependencies. Transient GET failures may be retried within a bounded budget; mutations are not blindly retried. If Gateway is unavailable, destinations remain independently buildable, but cross-repository automation is deferred until the authorized control plane is available.

### 10.7 Architecture decisions

- [Template maintenance architecture](architecture/template-maintenance.md)
- [Existing repository adoption architecture](architecture/bootstrap-adoption-architecture.md)
- [Independent component ownership](architecture/component-ownership.md)
- [Pending Work recovery](architecture/pending-work-recovery.md)
- [Skill customization contract](architecture/skill-customization.md)

These accepted documents remain authoritative for their detailed contracts; this specification links rather than duplicates them.

## 11. Security, Privacy, and Regulatory Applicability

### Threat model and trust boundaries

Relevant threats include an untrusted Issue author attempting to dispatch privileged work, an App installation with excessive or missing permissions, a stale/malicious source revision, destination branch drift, ambiguous ownership, leaked workflow logs, and replay of an ambiguous mutation.

### Authentication and authorization

- Cross-repository operations use an explicitly configured GitHub App and target-scoped installation tokens.
- Gateway verifies the authenticated actor and the actor's effective repository permission before dispatch.
- Operations are allowlisted; callers do not supply arbitrary shell commands, URLs, tokens, or arbitrary GraphQL documents.
- Task-v1 actor and task-type policy is validated before execution.
- Permissions are qualified for the exact target and operation; qualification does not itself grant or change permissions.

### Secrets, encryption, and audit

Bootstrap does not copy App secrets or credentials into destinations. Short-lived tokens are handled by the workflow/Gateway runtime and must not be written to repository files or logs. GitHub provides transport and platform storage controls; repository owners remain responsible for their account security and secret settings. Mutation evidence and sanitized workflow results provide auditability.

### Privacy and data minimization

Only bounded repository metadata and content in explicitly declared Bootstrap-managed paths are needed for the product workflows; this can include private destination repositories when the authorized App installation can read them. The Pending Work index intentionally omits Issue titles/bodies, PR titles, review decisions, check states, and unrelated application data. Consumer rollout summaries use reason counts and do not expose target identities or raw file paths.

### Jurisdiction and regulation

The product is cross-industry developer tooling. No sector-specific regulatory applicability or compliance certification is established. Customers operating in regulated environments must assess their own GitHub data residency, access, retention, audit, and software-supply-chain obligations. Bootstrap does not claim regulatory compliance.

## 12. Industry-Specific Requirements

The current primary domain is developer tooling / platform engineering, not a regulated vertical. Relevant controls are repository ownership, least privilege, change review, provenance, auditability, data minimization, and recovery. Healthcare, finance, HR, industrial, education, energy, and other sector-specific controls are not claimed. If a customer uses Bootstrap in such a sector, the destination's domain controls remain authoritative and require separate assessment.

## 13. UX, Accessibility, and Localization

- Primary interface surfaces are GitHub repository pages, Issues, pull requests, Actions runs, and Markdown documentation.
- The product has no separate hosted dashboard or custom end-user application UI.
- Success and failure should be expressed through concise PR/Issue status, stable reason codes, and sanitized workflow summaries.
- Documentation is currently English. Additional languages and formal accessibility targets are OPEN.
- Time-sensitive evidence should use explicit UTC timestamps and exact commit/run identifiers.

## 14. Deployment and Operations

### Installation and prerequisites

- New repositories are created using GitHub's template mechanism.
- Existing repositories use the bounded adoption workflow.
- Gateway-backed operations require an explicitly configured GitHub App installation and the operation-specific permissions.
- GitHub Actions must be enabled in the destination; template copying alone does not copy repository settings, secrets, App installations, or permissions.

### Configuration and environment separation

Bootstrap configuration and manifests contain non-secret repository identities, immutable refs, versions, and ownership metadata. Credentials are runtime-provided by GitHub/Gateway and are never committed. Bootstrap and Gateway components are independently versioned and independently owned.

### Supported deployment modes

- GitHub.com repository template plus Actions.
- Optional Gateway-backed cross-repository orchestration.
- Destination-local use of the shared scripts where the documented contract permits it.

GitHub Enterprise Server compatibility, self-hosted runner support, and offline operation are OPEN until tested and documented.

### Observability

- GitHub Actions run status, job summaries, and sanitized logs.
- PR/Issue links and immutable source/destination SHAs.
- Machine-readable plan/result status and stable reason codes.
- Release asset digests and distribution workflow artifacts.

### Backup, restore, and disaster recovery

Bootstrap does not provide repository backup. Destination owners rely on their GitHub organization/account backup and retention practices. The Pending Work index is rebuildable from live GitHub state when collection coverage is complete; it is not the sole copy of task content.

### Upgrade, rollback, and compatibility

Upgrades use immutable source commits and a compatibility matrix. A destination update is a PR and can be reverted through normal destination Git history and review. Automatic rollback of a fleet-wide rollout is not implemented as a general transaction; any rollback must be a new reviewed destination change. Exact rollback automation is OPEN.

### Support and maintenance ownership

Product owner, support response expectations, and maintenance SLA are OPEN.

## 15. Quality Strategy and Test Plan

- **Unit tests:** schema validation, path ownership, digest comparison, conflict classification, deterministic planning, retry policy, and state serialization.
- **Contract tests:** manifest-v2, compatibility, Task-v1, Gateway request, and Pending Work schema.
- **Integration tests:** GitHub API behavior, PR creation/read-back, App permission qualification, and workflow lifecycle.
- **End-to-end tests:** Initialize/Adopt/Update and Pending Work workflows in CI with exact immutable refs.
- **Security tests:** untrusted actor rejection, least-privilege permission checks, no secret persistence, and no default-branch mutation.
- **Failure/recovery tests:** stale destination SHA, missing/ambiguous refs, transient GET failures, non-retryable mutations, incomplete inventory, and local drift.
- **Performance tests:** no validated fleet-scale capacity target currently exists. A controlled benchmark must define the installation size, runner capacity, GitHub API quota assumptions, p50/p95 latency, and failure thresholds before any capacity claim.
- **Evidence retention:** PR checks, workflow runs, release manifests, artifact digests, and issue-linked acceptance evidence.
- **Current evidence:** The repository-owned Task-v1 test task passed 818 tests on Bootstrap main SHA 2a4f666e054a3973f2c461c8621ea45b2e12068e on 2026-12-28 (run [#52342402326](https://github.com/mojtaba-arvin/github-repository-bootstrap/actions/runs/52342402326)). This is a point-in-time test result, not a production or scale benchmark.

## 16. Delivery Plan and Milestones

| Milestone | Outcome / deliverables | Dependencies | Acceptance gate | Status |
|---|---|---|---|---|
| M0 — Product definition | Product positioning, audience hypotheses, scope and explicit open decisions | Repository purpose and user evidence | Positioning is documented; external validation is not implied | IMPLEMENTED |
| M1 — Architecture and contracts | Ownership model, manifest, adoption/update contracts, Gateway boundaries, recovery model | M0 | Accepted architecture documents and versioned contracts exist | IMPLEMENTED |
| M2 — Foundation | Template, policy/Skill catalog, Task-v1, CI and release foundation | M1 | Exact-head policy and test gates pass; reproducible source release | VERIFIED for current v1.2.2 source/test evidence |
| M3 — Core repository workflows | Initialize, Adopt, Update, Pending Work recovery | M2 | Each workflow produces deterministic destination-owned outcomes and read-back evidence | IMPLEMENTED |
| M4 — Automatic rollout hardening | Full-scope enrolled-consumer discovery, Preview/Apply orchestration, safe retries, fail-closed behavior, self-adoption | M3 and compatible Gateway | Every eligible consumer has a verified terminal outcome or explicit reasoned deferral; no false-success run | Bootstrap implementation VERIFIED; full-scope consumer rollout remains open in Gateway Issue #17441 |
| M5 — Stable release and distribution | Immutable versioned source, compatibility descriptor, archives, checksums, publication record | M2–M4 source readiness | Release/tag/assets read back; immutable digests verified | VERIFIED for v1.2.2 publication |
| M6 — Scale and user validation | Representative multi-repository benchmark, adoption feedback, measurable outcome baselines | M4 and external participants | Published benchmark protocol/results and user validation | PLANNED |

Milestone status applies only to the stated deliverable and evidence boundary. It does not imply that every downstream repository is updated or that the product is production-ready.

## 17. Execution Backlog

| ID | Objective | Dependencies | Deliverable / acceptance | Status |
|---|---|---|---|---|
| BOOT-1005 | Complete policy-driven automatic updates for enrolled repositories | Bootstrap v1.2.2 release, Gateway GH-021 source pin and fail-closed rollout, destination CI/read-back | Full-scope Preview/Apply with verified terminal outcomes; preserve local drift; close only after final main read-back | CLOSED — Bootstrap implementation completed; remaining consumer rollout is tracked by [Gateway Issue #17441](https://github.com/mojtaba-arvin/github-agent-gateway/issues/17441) |
| BOOT-1110 | Establish this execution specification and roadmap | Existing README, positioning and architecture evidence | Merge this document and verify exact main SHA | COMPLETED — [Issue #1110](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/1110) is closed; this specification is maintained as repository-owned documentation |
| BOOT-STATE | Maintain the machine-owned Pending Work snapshot | Destination-owned workflow and schema-v2 contract | Keep exactly one reserved open state Issue; rebuild from live state | OPERATIONAL STATE, not a human backlog task — [Issue #530](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/530) |

Completed historical work remains linked through the accepted [template maintenance program #19](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/19), [adoption program #149](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/149), and their closed child Issues. Do not reopen or duplicate those completed work items without new evidence.

## 18. Release and Distribution

- **Versioning:** semantic versioning with immutable release tags; Bootstrap and Gateway version independently.
- **Current stable release:** Bootstrap v1.2.2 at immutable tag target 2a4f666e054a3973f2c461c8621ea45b2e12068e.
- **Functional source snapshot:** `80f02e80e00934e672d614608c3f5565108ccd50`.
- **Distribution:** source archives, compatibility descriptor, release manifest, and SHA256SUMS.
- **Provenance:** release PRs, workflow run, artifact identity, remote asset digests, and post-publication evidence are recorded in [the v1.2.2 release record](releases/v1.2.2.md).
- **Compatibility:** the exact Bootstrap 1.2.2 + Gateway 0.8.3 pair is registered. Gateway PR [#18668](https://github.com/mojtaba-arvin/github-agent-gateway/pull/18668) merged and advanced GH-021 Template Update and self-adoption source pins to release commit 2a4f666e054a3973f2c461c8621ea45b2e12068e; earlier immutable source pins remain only for already-bound work. Consumer Preview/Apply and full-scope rollout remain separate and open in Gateway Issue #17441.
- **Installation/upgrade:** use GitHub template creation or the documented adoption/update workflows; never imply that template copying installs settings, Apps, permissions, or secrets.
- **Rollback:** revert a destination PR through destination governance; fleet-wide rollback automation remains OPEN.

## 19. Risks and Mitigations

| Risk | Likelihood / impact | Mitigation | Owner | Trigger / evidence |
|---|---|---|---|---|
| GitHub API quota, 5xx, or runner saturation | Medium / High | Bounded GET retries, no blind mutation retries, fail-closed workflow, reasoned deferral | Gateway / repository maintainers | HTTP 429/5xx, workflow queue delay, API usage evidence |
| Destination local drift or ambiguous ownership | High / Medium | Explicit ownership, digest checks, no silent overwrite, structured conflict reason | Destination maintainer | Managed-path digest mismatch |
| App installation permission drift | Medium / High | Exact-target GH-022 qualification and least-privilege scopes | Gateway / destination owner | Permission qualification failure |
| Missed scheduled/event notification | Medium / Medium | Scheduled reconciliation and rebuild-from-live-state recovery | Gateway | No recent reconciliation run or stale snapshot |
| Compatibility/schema mismatch | Medium / High | Immutable source pins, compatibility matrix, registered migrations, fail-closed unknown versions | Bootstrap maintainers | Unknown schema or unsupported pair |
| Central Gateway unavailable | Medium / Medium | Destination independence; defer cross-repo orchestration, do not block local builds | Destination maintainers | Gateway outage or unavailable App |
| Incomplete or stale recovery index | Medium / Medium | Per-collection coverage, rebuild from live state, never infer absence from incomplete scans | Destination workflow owner | Coverage false or ambiguous relationship |
| Unsupported market or scale assumptions | High / Medium | Mark as OPEN; conduct user research and controlled benchmark before claims | Product owner OPEN | No validated user/scale evidence |

## 20. Success Metrics and Product Validation

The metrics below are proposed measurement definitions, not claims that targets have already been met.

| Metric | Definition | Baseline / target |
|---|---|---|
| Safe update completion | Eligible consumers ending in verified merge or explicit policy-safe deferral divided by eligible consumers | Baseline OPEN; target OPEN |
| Ownership safety | Count of repository-owned/owner-managed/external files overwritten by Bootstrap | Target: 0 |
| Default-branch safety | Count of direct default-branch writes by Initialize/Adopt/Update Apply | Target: 0 |
| PR read-back integrity | Successful operations whose exact PR head and changed-path digests match the plan | Target: 100% of reported successes |
| Recovery completeness | Pending Work refreshes with complete PR/Issue/branch collection coverage | Baseline OPEN; target OPEN |
| Time to usable initialization | Time from template creation to verified initialization PR | Baseline OPEN |
| Update lead time | Time from verified stable release to terminal consumer outcome | Baseline OPEN |
| User validation | Maintainer feedback, task completion, and observed reduction in manual maintenance | No external validation currently claimed |

A consumer inventory count is not a capacity benchmark. A passing test suite is not market validation or production readiness.

## 21. Definition of Done and Status Semantics

- **PLANNED:** scope and acceptance are defined, but the capability or milestone is not implemented.
- **IMPLEMENTED:** code, configuration, or documentation exists; this alone does not establish correctness or operational acceptance.
- **VERIFIED:** the stated acceptance criteria passed with reproducible evidence at an identified commit, version, or workflow run.
- A release is not production-ready solely because CI passes.
- A rollout is not complete because a workflow returns success; every target must have a verified terminal result or an explicit policy-safe deferral.
- A branch is not disposable until its useful content is preserved or explicitly proven obsolete and the guarded lifecycle operation verifies deletion.
- A missing result, incomplete inventory, or inaccessible source is not proof of success or absence.

## 22. Open Decisions and Assumptions

| ID | Decision / assumption | Why it matters | Owner | Due / trigger | Status |
|---|---|---|---|---|---|
| D-001 | Product owner and support owner | Defines prioritization and maintenance responsibility | OPEN | Before a support commitment | OPEN |
| D-002 | Primary customer segment and buyer | Determines product focus and validation plan | OPEN | Before market positioning claims | OPEN |
| D-003 | Commercial/sustainability model | Determines whether paid support or hosted services are appropriate | OPEN | Before commercial commitments | OPEN |
| D-004 | Validated repository-count and throughput target | Prevents unsupported scale claims | OPEN | Before capacity commitments | OPEN |
| D-005 | GitHub Enterprise Server and self-hosted runner support | Affects API, Actions, and installation compatibility | OPEN | Before publishing support matrix | OPEN |
| D-006 | Formal service-level and support expectations | Needed only if an operational service is offered | OPEN | Before any SLA | OPEN |
| D-007 | Fleet-wide rollback automation | Determines recovery behavior after a bad compatible release | OPEN | Before claiming automated rollback | OPEN |
| D-008 | External user validation and outcome baseline | Required to substantiate value and adoption claims | OPEN | Before product-market claims | OPEN |
| D-009 | Accessibility and localization targets | Determines documentation and UX investment | OPEN | Before expanding beyond current English GitHub surfaces | OPEN |

## 23. Change History

| Date | Version | Change | Evidence / decision |
|---|---|---|---|
| 2026-12-26 | 1.0 | Initial evidence-grounded execution specification and dependency-ordered roadmap | Issue #1110; README, positioning, accepted architecture, manifest, tests, and v1.0.15 release record |
