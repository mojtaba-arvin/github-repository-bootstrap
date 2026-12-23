# Release-driven Gateway compatibility handshake

**Status:** Proposed implementation contract (tracked by [#960](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/960))  
**Decision date:** 2026-12-23

## Context

Bootstrap and Gateway have independent release lifecycles. Bootstrap publishes immutable, tag-bound source assets. Existing-consumer Template Update is separately allowlisted by Gateway's executable API contract, capability catalog, tests, and operator Skill. A new Bootstrap release can therefore exist before Gateway accepts its functional source commit. A rejected GH-021 Preview is a late and expensive way to discover this mismatch.

The v0.2.20 rollout exposed the defect: the Bootstrap release was published, but Gateway v0.3.2 still authorized the previous Bootstrap source for existing-consumer Template Update. The initial-adoption source pin is a different contract and must not be changed as a side effect.

## Decision

Use a **pull-based, release-driven compatibility handshake**. Bootstrap publishes verifiable compatibility metadata as part of its normal tag-bound distribution. Gateway independently discovers that public metadata on a schedule or manual dispatch, validates it, and proposes a normal reviewed compatibility PR. Bootstrap publication never waits for Gateway, and Bootstrap stores no Gateway write credential.

The protocol has three distinct stages:

1. **Published:** the Bootstrap release and its immutable metadata are valid.
2. **Gateway-compatible:** a Gateway PR has passed its full contract gate and the compatible Gateway release is published and read back.
3. **Consumer-previewable:** the running Gateway instance advertises and executes the new Template Update source contract.

A release is not consumer-previewable merely because its tag exists or a Gateway PR was opened.

## Compatibility descriptor

The tag-bound distribution must include a canonical JSON descriptor with at least:

- descriptor schema version;
- component name and stable release version;
- immutable tag name and full tag/release commit SHA;
- functional source commit SHA used by Template Update (not interchangeable with the tag commit);
- Bootstrap manifest schema version;
- Gateway operation identifier and compatibility channel (existing-consumer Template Update);
- minimum Gateway protocol/API contract version, where applicable;
- release URL and SHA-256 for the descriptor and source distribution.

The builder must derive values from the checked-out tag and its generated release manifest. It must reject missing, malformed, contradictory, or non-immutable provenance. JSON serialization must be deterministic. The descriptor must never claim that Gateway compatibility is already active; that status is Gateway runtime evidence.

## Gateway discovery and reconciliation

Gateway owns the write side. A scheduled and manually dispatchable Gateway workflow pulls the public Bootstrap Releases API and fetches the descriptor for each stable release. It must:

- verify the published asset digest and exact tag/release commit;
- validate the descriptor schema and cross-check VERSION, manifest, and release-manifest provenance;
- process releases in semantic-version order while deduplicating by immutable release SHA plus descriptor digest;
- preserve a single idempotent compatibility branch/PR for a given release;
- update the executable Template Update source registry, capability catalog, operation-specific schema/fixtures, regression tests, Skill documentation, changelog, and Gateway version together;
- retain prior sources only where they are required as explicit historical Apply/migration compatibility, never as the new Preview source;
- keep the initial-adoption source contract separate and unchanged unless its own schema migration is explicitly required;
- stop and report a deterministic failure for unsupported descriptor/schema/protocol changes rather than guessing.

The workflow uses Gateway's own repository permissions and review policy. It must not require a token, PAT, App private key, or write permission in Bootstrap. PR creation and release publication remain subject to Gateway's existing checks and release policy.

## Consumer rollout

After the compatible Gateway release is published, a separate bounded reconciliation may replay or create GH-021 Preview requests for an explicitly discovered set of public consumers. It must be idempotent, rate-limited, and record each target's terminal result. It must not Apply automatically.

Apply remains a separate operation requiring a fresh READY Preview, exact destination base SHA, plan digest, idempotency key, target authorization, and existing per-repository protections. Conflicts or customized managed files remain per-consumer outcomes; one target failure must not block unrelated targets.

## Bootstrap-side status

Bootstrap release metadata records only facts it can prove locally. Compatibility status is external and must be represented separately, with explicit states such as:

- PENDING_GATEWAY: release is valid, Gateway compatibility not yet proven;
- GATEWAY_PR_OPEN: a matching Gateway compatibility PR exists;
- READY: exact compatible Gateway release and runtime capability evidence are verified;
- FAILED: Gateway rejected or could not safely reconcile the descriptor.

No state may be inferred from version-number comparison alone. Store exact Gateway release tag, source commit, workflow/run URL, descriptor digest, and observed timestamp when evidence exists. A stale or unavailable Gateway must leave the Bootstrap release valid and visibly pending.

## Reliability and security invariants

- Bootstrap release succeeds independently of Gateway availability.
- Discovery is pull-based from Gateway; no cross-repository write credential is stored in Bootstrap.
- Repeated schedule/manual runs produce no duplicate branches, PRs, or requests.
- Out-of-order release discovery cannot downgrade the active source.
- Historical immutable compatibility evidence is preserved.
- Preview and Apply remain distinct; no release event can silently mutate consumer repositories.
- Missing permissions, incomplete pages, invalid digests, malformed metadata, stale refs, and unsupported contracts fail closed.
- Every state transition has exact immutable provenance and a durable audit record.

## Verification

Tests must cover descriptor determinism, exact tag/source commit distinction, manifest/version mismatch, digest mismatch, malformed metadata, duplicate discovery, out-of-order releases, retry after partial failure, preservation of historical Apply-only sources, separation from initial adoption, and the rule that no consumer Apply is triggered by release discovery.

A live acceptance run must demonstrate: publish a fixture release; Gateway discovers it; exactly one compatibility PR is created; checks pass; Gateway release is published; Gateway runtime advertises the exact new source; and Preview replay becomes eligible without automatically applying any consumer update.

## Rollout boundary

The Bootstrap v0.2.20 / Gateway v0.3.2 mismatch was the historical incident tracked by [Gateway Issue #13084](https://github.com/mojtaba-arvin/github-agent-gateway/issues/13084), which is now closed as completed. Treat that incident as resolved, not as the current compatibility state. For every later Bootstrap release, use the release-specific PENDING_GATEWAY, GATEWAY_PR_OPEN, READY, or FAILED evidence above; never infer consumer-previewability from the historical fix or from version numbers alone.
