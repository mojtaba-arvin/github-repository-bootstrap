# GitHub Repository Bootstrap

[GitHub Repository Bootstrap — repository template for AI agent pending-work recovery](https://mojtaba-arvin.github.io/github-repository-bootstrap/)

**A GitHub-native foundation for repository standards and agent work recovery—without surrendering repository ownership to an external control plane.**

A conventional repository template solves the first day of a project. Bootstrap addresses two harder lifecycle problems: safely evolving shared engineering standards, and giving AI agents durable, recoverable work state without introducing an external state service or transferring repository ownership.

This repository is both the maintained implementation and the canonical GitHub template source. It supports three deliberate workflows:

- **Initialize** new repositories from a reusable engineering baseline.
- **Adopt** existing repositories through read-only assessment and a reviewable pull request, without recreating the project.
- **Update** shared, explicitly managed files from an immutable Bootstrap revision through a deterministic plan and destination pull request.

The design is ownership-aware: shared files can evolve, while project-owned files, owner-managed settings, and independently managed components remain outside the updater's write authority.

## Why this exists

Templates are useful scaffolding, but copying files does not provide a safe update lifecycle. A broad synchronization script can overwrite project-specific decisions; a mandatory central service can make otherwise independent repositories operationally dependent on it. Bootstrap takes a different approach: versioned shared capabilities, explicit file ownership, conflict detection, reviewed changes, and destination-owned acceptance.

## Engineering principles

- **Independent repositories:** a destination remains buildable and maintainable without a live dependency on Bootstrap or Gateway.
- **Explicit ownership:** only paths marked `bootstrap-managed` are eligible for shared updates.
- **Immutable inputs:** updates use a pinned 40-character source commit rather than a floating branch.
- **Plan before mutation:** preview and apply are separate; stale state, digest mismatches, and conflicts stop the operation.
- **Pull-request governance:** changes are proposed on a branch, checked by the destination's own CI, and merged by its maintainers.
- **Verified outcomes:** the updater reads back the resulting PR head and checks the expected file content and modes.
- **Repository-native agent recovery:** one machine-owned Issue stores a compact recovery index; one destination-owned workflow is the only writer; agents read the state and resume exact work rather than publishing competing snapshots.

## Repository-native Agent coordination and recovery

Agents can crash, lose context, or run concurrently. Bootstrap does not solve that by adding an Agent Manager, State Server, database, or external queue. The destination repository owns its own recovery state:

![Pending Work lifecycle for AI agents](website/public/repository-bootstrap-800-light.gif)

*The diagram shows how agents discover, claim, resume, and hand off repository-owned work through the Pending Work index.*

- **One state record:** a dedicated open GitHub Issue (`chore: bootstrap pending-work state`, labeled `bootstrap:state`) stores a compact, schema-validated index of relevant Issue/branch/PR relationships.
- **One canonical writer:** the destination-owned `pending-actions.yml` workflow creates, rebuilds, repairs, and verifies that Issue. Agents are readers; they must not edit its title, label, or body.
- **Event-driven refresh:** relevant Issue, PR, and issue-linked branch events trigger refreshes; a scheduled refresh repairs missed event paths. Each refresh rebuilds the snapshot from current GitHub state instead of applying event deltas.
- **Serialized publication:** the writer uses a repository-scoped GitHub Actions concurrency group that serializes refresh publication without cancelling the active run.
- **Deterministic claims:** agents converge on `<type>/issue-N`, where type is derived from the Issue title. Only a genuinely unrecoverable task uses `<same-type>/issue-N-recovery-K`. GitHub's atomic create-ref operation is the claim boundary; an existing ref is read back and reused, never overwritten or replaced with an alternate name.
- **Fail-closed recovery:** ambiguous or unknown Issue/branch/PR relationships are not guessed. Partial collection coverage never proves absence; stale and orphaned work is surfaced for inspection, not automatically deleted.

This makes recovery independent of an individual agent's memory. A replacement agent can read the repository-owned index and continue from the recorded refs, while the repository retains the only write authority for the shared snapshot. The index is eventually consistent—not a transactional event ledger—and the design does not promise zero duplicate risk during the refresh gap. See [Pending Work Recovery and Auto-merge Lifecycle](docs/architecture/pending-work-recovery.md) for triggers, schema, permissions, consistency limits, and recovery rules.

## Product scope

See [project positioning and repository metadata](docs/project-positioning.md) for the product problem, intended audience, evidence-based category positioning, and recommended GitHub About metadata.

The product is a **repository template with safe maintenance and repository-native agent recovery**, not a repository fleet manager or autonomous agent runtime.

- Each destination repository remains independent and does not need this repository or the Gateway at runtime.
- Shared updates are limited to explicitly `bootstrap-managed` paths.
- Project-owned and owner-managed files/settings are preserved.
- Shared changes are pinned, reviewed in a destination pull request, and validated by that destination's own CI.
- Agent recovery requires no external database, hosted state server, fleet dashboard, or external queue. GitHub Issues and Actions provide the repository-local state and serialized writer path.
- A configured Gateway may optionally handle privileged cross-repository operations; it is not the writer or storage layer for the Pending Work snapshot.

See [the accepted template maintenance architecture](docs/architecture/template-maintenance.md), [existing-repository adoption architecture](docs/architecture/bootstrap-adoption-architecture.md), [adoption program #149](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/149), and [template maintenance issue #19](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/19).

## Create a new repository

1. Open this repository and choose **Use this template → Create a new repository**.
2. Select the destination owner (Personal account or Organization), name, and visibility. Personal-owned repositories are fully supported; no Organization is required.
3. Create the repository. GitHub copies default-branch files into a new repository with fresh, unrelated Git history.
4. Have the configured central Gateway initialize the destination. The agent submits a Gateway request; Gateway verifies the human requester's effective `admin` permission and dispatches the destination-owned **Initialize template repository** workflow at the exact current default-branch SHA. No local clone, local `gh auth`, or manual Actions dispatch is required. Set `preview_only=true` for a read-only preview.
5. Review and merge the initialization PR. It updates destination identity/provenance, enrolls the Gateway-verified administrator as the initial Task-v1 actor, and clears copied source verification evidence. It does not push directly to the default branch.
6. After the initialization PR's exact-head `PR gate` succeeds, have a repository administrator run the Bootstrap administration reconciler with that exact PR-head SHA. It installs and reads back the active all-branches naming Ruleset, protected semantic-version tag Ruleset, and main governance Ruleset. It also verifies/enables GitHub Actions pull-request creation through the configured Gateway GH-003 operation, preserving the existing default workflow-token permission. The target App needs repository `Administration:read` to inspect and `Administration:write` to enable it; failure is reported as incomplete, with the exact manual setting path. A template copy or initialization PR alone never configures GitHub administration.
7. Replace project-specific README sections and review `AGENTS.md`, issue/PR templates, workflows, and engineering policy. Keep only checks that match the new project's real build/test conventions.
8. Ensure GitHub Actions is enabled and the configured Gateway App installation includes the destination. If the App is configured for selected repositories, include the new destination. GitHub template creation does not copy Actions settings or App installations.
9. Verify the destination's own CI, rulesets, branch protection, token permissions, and task-v1 behavior before describing it as operational.

### Trusted actor security boundary

The Gateway initialization path uses correlated Issues from the same trusted human. Gateway verifies effective repository `admin` permission and injects actor identity and source Issue context into the destination workflow; the caller cannot spoof those values. The destination verifies both Gateway results, freshness, exact target run/SHA, Gateway App identity, and workflow dispatcher identity before creating the initialization PR.

The numeric GitHub user ID entries in `.github/agent-policy.json` authorize Task-v1 execution only. They do not restrict ordinary repository collaboration, agent-assisted development through normal PRs, or PR merging; those remain governed by GitHub permissions and rulesets. Additional actors are changed through a reviewed PR that updates policy and manifest allowlists together. For a Personal-owned repository, the Task-v1 workflow also adds the authenticated repository owner to a job-local runtime policy copy only when the GitHub event reports owner type `User` and the actor ID exactly matches the repository owner ID. That runtime authorization does not persist the ID or modify the canonical policy/manifest. Organization owners/admins and non-owner actors are not automatically authorized by this runtime path.

### Emergency local fallback

The local initializer is an emergency/developer fallback only. It requires a clone and authenticated GitHub CLI session; it does not provide Gateway identity attestation.

```bash
gh repo clone OWNER/NEW-REPOSITORY
cd NEW-REPOSITORY
bash scripts/github-repository-bootstrap/initialize-template.sh
bash scripts/github-repository-bootstrap/initialize-template.sh --apply
```

It uses Git, Python 3, and the standard library only. It does not install third-party packages.

## Adoption overview

Repositories that were not created from this template can adopt Bootstrap without being recreated. Adoption inventories the destination at an exact commit, produces a read-only plan, and proposes compatible Bootstrap capabilities plus a destination-specific manifest through one reviewable PR. Existing project-owned files and stronger governance are preserved; conflicts are reported rather than overwritten. After the adoption PR is merged, future Skills and baseline updates use the same pinned, PR-oriented template updater described below. Existing repositories can be retrofitted through the `bootstrap-adoption` Agent Skill using the authenticated GitHub integration; no destination clone or local GitHub CLI is required. See the [adoption architecture](docs/architecture/bootstrap-adoption-architecture.md) and [tracking epic #149](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/149). The shared Connector/Gateway execution contract is documented in [adoption-execution-contract.md](docs/architecture/adoption-execution-contract.md); Gateway repository installation is part of the same Bootstrap adoption PR; central App-backed API capabilities are still reported as unverified until their exact live acceptance passes.

## Migrate an existing Bootstrap manifest

If adoption preview reports `MIGRATION_REQUIRED`, use the registered remote manifest migration. Preview is read-only:

```bash
make template-migrate TARGET_REPOSITORY=OWNER/REPOSITORY SOURCE_SHA=FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA
```

After reviewing a ready plan, create a PR that changes only the destination manifest:

```bash
make template-migrate TARGET_REPOSITORY=OWNER/REPOSITORY SOURCE_SHA=FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA APPLY=true
```

The migration supports only the registered v1-to-v2 transition. It validates the legacy schema, current component compatibility, repository identity, and any existing trusted-actor allowlist against the target agent policy. It clears old verification evidence because a schema migration is not fresh proof about the destination. Unknown/future schemas and inconsistent policy state fail closed. After the migration PR is merged, use the Gateway-owned Template Update Preview/Apply API for future shared updates; no target-local update runner is required.

## What the template provides

- Portable Engineering Baseline v1 and its validators.
- Agent guidance and an optional read-only target-local Task-v1 workflow.
- Destination-owned, Gateway-dispatched initialization with human-admin attestation, preview mode, and issue-linked PR creation.
- Root-level Issue Forms, a PR template, and a security reporting policy.
- Issue/PR governance checks, branch and commit-message validators.
- A schema-v2 manifest with explicit desired, observed, applied, migration, and ownership state.
- Read-only observation/audit/planning and safe local creation of missing managed files.
- Tests and operator/architecture documentation.

A generated repository is a starting point, not a claim that its settings, CI, or application are already operational.

## Shared public Agent Skills

The public Agent Skills architecture has been redesigned before first consumer adoption. The canonical 17-Skill library is in [.agents/skills/](.agents/skills/), with a [discovery catalog](.agents/skills/README.md), [host compatibility guide](docs/architecture/agent-skill-host-compatibility.md), and [architecture decision](docs/architecture/agent-skills-architecture-redesign.md).

This repository maintains 16 canonical public Agent Skills spanning GitHub operations, engineering standards/evidence, backlog management, data enablement, developer tooling, OCI acceptance, change governance, and repository engineering governance. The destination AGENTS.md points agents to the [public Skill catalog](.agents/skills/README.md), which defines conditional invocation and immutable snapshot selection. These files are versioned together at a full Bootstrap commit SHA and digest-checked as Bootstrap-managed paths; a consumer adopts a new snapshot only through an explicit, reviewed update PR.

The Skills define portable contracts; target repositories retain their own governance and stronger controls. Gateway-specific privileged-operation procedures remain owned by the [GitHub Agent Gateway](https://github.com/mojtaba-arvin/github-agent-gateway).

## What GitHub does not copy

GitHub template creation copies repository contents, not operational state. It does not copy:

- Issues, pull requests, discussions, comments, milestones, Projects, releases, tags, or Git history.
- Branch protection, rulesets, Actions settings, environments, secrets, variables, webhooks, deploy keys, installed GitHub Apps, or external CI connections.
- Collaborators, teams, Organization membership, or other access grants.

Configure these independently in each destination. Never place credentials or owner-specific identity values in reusable template files. See [GitHub's template repository documentation](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template).

## Personal-first; Organization capabilities are optional

- **Personal account:** the baseline, governance, bootstrap scripts, and target-local Task-v1 workflow support Personal-owned repositories.
- **Organization account:** the same baseline works in an Organization. The standard Gateway path supports both Personal and Organization-owned destinations. Gateway verifies the initiating human's effective `admin` role, including inherited grants, before dispatching initialization.
- **No Organization dependency:** Bootstrap neither requires an Organization nor uses Organization Projects. Organization Projects v2 (GH-018) is a separate, optional Gateway capability; it is not installed or configured by this template.
- **Gateway orchestration:** Gateway authenticates the requester and dispatches initialization. The initializer runs on the destination repository's own Actions Runner.
- **No ownership coupling:** template owner, Gateway operator, and destination owner are independent.

For public-upstream Gateway operations, only verified public targets are eligible. Private targets must not send identifiers or operational data to a public Issue Inbox; use an appropriately private operator-controlled Gateway instance if central Gateway operations are needed.

## Run an adoption preview

From a Bootstrap checkout with GitHub CLI authenticated, run a read-only adoption preview against a pinned Bootstrap commit. The destination repository does not need to be cloned:

```bash
make template-adopt TARGET_REPOSITORY=OWNER/REPOSITORY SOURCE_SHA=FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA
```

To create a reviewed adoption PR after inspecting a ready plan, add `APPLY=true`:

```bash
make template-adopt TARGET_REPOSITORY=OWNER/REPOSITORY SOURCE_SHA=FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA APPLY=true
```

Preview requires read access. Applying requires destination Contents:write, Workflows:write, Issues:write, and Pull requests:write. The command uses the authenticated GitHub CLI identity and a Bootstrap checkout at the exact requested source SHA; the destination does not need to be cloned. It never writes to the default branch or changes settings/secrets. The standard-agent profile installs Bootstrap Skills, engineering policies, the Task-v1 read-only workflow, and the Gateway-owned installation bundle. The target-local template-update workflow is now a read-only deprecation shim; all agent-driven shared updates execute through Gateway. Bootstrap automatically loads the canonical Gateway Skill from the immutable Gateway repository/ref pinned in its own config and lock; users do not install Gateway or provide a second repository argument. The Gateway Skill itself is not copied into the destination. Gateway-owned files remain externally managed and cannot be overwritten by Bootstrap updates. Template-initialization-only workflows and owner administration scripts are explicitly excluded. For Personal-owned repositories, the authenticated owner can use the existing Task-v1 tasks through the job-local runtime authorization described above, without a persisted owner ID. Organization-owned repositories and non-owner actors remain fail-closed unless a trusted actor is explicitly enrolled through a reviewed change that updates the policy and manifest allowlists together. Existing schema-v2 adopters are routed to the existing update workflow; supported legacy manifests are routed to migration; unknown or conflicting states fail closed. See the [adoption architecture](docs/architecture/bootstrap-adoption-architecture.md).

## Manifest lifecycle and shared baseline updates

The manifest is versioned independently from the engineering policy. See [the v2 schema](bootstrap-manifest.schema.json), [the v1 migration schema](bootstrap-manifest-v1.schema.json), and [the observed snapshot schema](bootstrap-observed-state.schema.json).

Validate the current manifest with `python3 scripts/github-repository-bootstrap/manifest_state.py validate` or `make manifest-validate`. Legacy schema-v1 manifests can be migrated with `python3 scripts/github-repository-bootstrap/manifest_state.py migrate --manifest bootstrap-manifest.json` to preview the v2 result; add `--write` only after review.

`observe --repository OWNER/REPOSITORY` reads declared Bootstrap-managed paths through authenticated GitHub CLI at one resolved commit SHA. `audit` and `plan` are read-only and deterministic. The local `apply --target-root DIRECTORY --write` command remains a local create-only materializer; it never overwrites existing files or changes a remote repository.

### Propose a shared baseline update

**Preferred Agent path — Gateway-owned Preview/Apply.** Shared Bootstrap updates are executed by the configured central Gateway. The consumer does not dispatch a local workflow, does not mint a token, and does not use its `GITHUB_TOKEN` to create Issues, branches, commits, or PRs. The old `.github/workflows/template-update.yml` remains only as a read-only deprecation shim that fails with a migration message.

1. Verify the exact target is public before creating a request in a public Gateway Inbox; private targets require the operator's private Gateway.
2. Submit one Gateway Issue Inbox request using the immutable Bootstrap source SHA currently approved by GH-021:

```text
gateway-request:v1
{
  "schema_version": 1,
  "request_id": "agent-20261210-template-preview-0001",
  "operation": "bootstrap.adoption",
  "target": {
    "repository": "OWNER/REPOSITORY"
  },
  "params": {
    "contract_version": 1,
    "operation": "template_update_preview",
    "source_commit": "GATEWAY_APPROVED_FULL_BOOTSTRAP_SHA"
  }
}
```

3. Continue only when the Gateway result reports a READY, read-only Preview. Record its exact `destination_base_sha` and `plan_digest`; review the changed path set and ownership/conflict inventory. Preview must report `no_writes=true` and `writes_performed=false`.
4. Submit a separate Apply request with a new request ID, the exact Preview `destination_base_sha` and `plan_digest`, and a newly generated unique `idempotency_key` (8–128 safe characters):

```text
gateway-request:v1
{
  "schema_version": 1,
  "request_id": "agent-20261210-template-apply-0001",
  "operation": "bootstrap.adoption",
  "target": {
    "repository": "OWNER/REPOSITORY"
  },
  "params": {
    "contract_version": 1,
    "operation": "template_update_apply",
    "source_commit": "GATEWAY_APPROVED_FULL_BOOTSTRAP_SHA",
    "destination_base_sha": "EXACT_40_CHARACTER_SHA_FROM_PREVIEW",
    "plan_digest": "EXACT_SHA256_FROM_PREVIEW",
    "idempotency_key": "EXACT_IDEMPOTENCY_KEY_FROM_PREVIEW"
  }
}
```

For an existing-PR update, include the same exact `existing_pr` object in Preview and Apply: `pull_request_number`, `tracking_issue_number`, `head_branch`, and `head_sha`. The Preview plan digest and deterministic idempotency key bind this context. The Apply contract recomputes Preview and rejects a stale base, changed source, or digest mismatch before writing. Gateway returns the deterministic `idempotency_key` in Preview; Apply must use that exact value and must not generate or substitute a key. The protected Gateway workflow mints the exact target-scoped GitHub App Installation Token plus a separate read-only Gateway Child token from the same installation. New-PR Preview uses Contents:read only; existing-PR Preview also uses Issues:read and Pull requests:read. New-PR Apply uses Contents:write, Workflows:write, Issues:write, and Pull requests:write; existing-PR Apply uses Contents:write, Workflows:write, Issues:read, and Pull requests:read. The Gateway supplies a trusted actor commit identity; Bootstrap receives only the injected API client and identity data, never a private key, JWT, or token.

A successful Apply creates or reuses one tracking Issue, branch, and PR. The Apply transaction never writes the default branch, directly merges, or enables per-PR Auto-merge. After exact PR-head read-back, the calling agent may enable Auto-merge on that PR under the separate repository Auto-merge policy, with all required protections intact. A Gateway dispatch or Apply response by itself is not completion.

**Local maintainer fallback.** The Make target remains available only for an explicitly authorized maintainer/developer with a local Bootstrap checkout and an authenticated GitHub CLI identity with source read access plus **Contents: write, Workflows: write, Issues: write, and Pull requests: write** on the destination. It is not the normal agent route, and the destination repository does not need to be cloned:

```bash
make template-update \
  TARGET_REPOSITORY=OWNER/REPOSITORY \
  SOURCE_SHA=FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA
```

Equivalent direct invocation:

```bash
python3 scripts/github-repository-bootstrap/template_update.py \
  --target-repository OWNER/REPOSITORY \
  --source-sha FULL_40_CHARACTER_BOOTSTRAP_COMMIT_SHA
```

Both local routes require the source SHA to resolve exactly and be an ancestor of the Bootstrap default branch. The destination must have a valid schema-v2 manifest and a component combination supported by the pinned compatibility matrix.

Update behavior is deliberately conservative:

- Only source paths explicitly marked `bootstrap-managed` are eligible. Destination `repository-owned` and `owner-managed` paths are skipped.
- A clean tracked file can be replaced; a missing managed file can be created.
- An existing untracked path is adopted only if its bytes already exactly match the source. Otherwise it is a conflict.
- A file whose current digest matches neither its recorded destination baseline nor the source digest blocks the entire update. No local edit is discarded.
- Removed source-managed paths are reported as conflicts; the updater does not delete files.
- The destination manifest's managed-file digests are advanced in the same proposed change.
- The updater rechecks the destination default-branch SHA, creates one issue-linked branch and PR, then reads back the exact PR head and verifies every proposed file digest and mode.
- Re-running reuses an existing PR only after verifying its source SHA, parent base SHA, branch ref, and file contents. An interrupted branch with the exact planned content can be resumed; a different branch is never overwritten.

A `BLOCKED` result creates no update branch or PR. A stale destination SHA requires a fresh Preview. The updater itself does not merge or enable Auto-merge; after a successful PR read-back, the calling agent may enable Auto-merge for that exact PR when the repository setting and required protections permit it. The updater does not change repository settings, secrets, collaborators, rulesets, or branch protection.

## Development and validation

Python 3.12+; the test suite uses the standard library only.

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_component_compatibility.py
```

See [AGENTS.md](AGENTS.md), [CONTRIBUTING.md](CONTRIBUTING.md), [repository governance](docs/repository-governance.md), and [template maintenance architecture](docs/architecture/template-maintenance.md).

## Template source status

**Template enabled.** The GitHub repository-template setting is enabled on this source repository. Use **Use this template** to create a new project.


## Gateway installation and operation model

Bootstrap installs a **target-local, read-only task-v1** workflow for `inspect`, `test`, and `build`. This is not the central Gateway administration API and cannot delete branches/refs, manage rulesets, or perform other privileged GitHub operations.

Privileged operations use the operator-configured central GitHub Agent Gateway repository's Issue Inbox and its GitHub App. **A dedicated Gateway ChatGPT tool, MCP server, or connector is not required.** An agent submits and reads the request through ordinary authenticated GitHub Issue create/read operations in the configured Gateway repository; GitHub Actions and the Gateway App execute the registered privileged operation. A missing direct connector mutation is therefore a routing signal to Gateway, not a tooling blocker. The operator's App must be installed on each target repository with the minimum permissions required. App credentials stay in the Gateway repository and are never copied into targets.

The exact routing, visibility checks, request envelope, result verification, and GH-005 guarded ref-deletion procedure are documented in [Gateway operation routing](docs/gateway-operation-routing.md). Template adopters must configure their own Gateway locator and App installation; no upstream operator's Gateway instance is assumed.


## Release lifecycle and compatibility

Bootstrap and Gateway have independent version streams. The machine-readable compatibility matrix records the current immutable component pins and explicitly supported version pairs; a release tag points to the final release-metadata commit, which can differ from the component source snapshot SHA. Development releases remain pre-releases and are not stable-channel installations.

See the [release lifecycle](docs/release-lifecycle.md), [versioning and compatibility policy](docs/versioning-policy.md), [tag governance](docs/architecture/version-tag-governance.md), and [component compatibility matrix](component-compatibility.json).


## Pending Work and Auto-merge

The machine-maintained Pending Work index, relationship/activity states, refresh and recovery behavior, agent preflight, and consistency limits are defined in the canonical [Pending Work Recovery and Auto-merge Lifecycle](docs/architecture/pending-work-recovery.md).

Repository-level Auto-merge is an administrator-controlled GitHub setting; template creation, adoption, and file updates do not change it. The canonical lifecycle document defines the Gateway operation, administrator fallback, and per-PR requirements.
