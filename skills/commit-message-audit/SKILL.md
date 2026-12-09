---

## Invocation and applicability

**Category:** Git & Change Governance.  
**Trigger:** When asked to audit commit subjects/PR titles, remediate eligible unmerged messages, or implement commit-message and PR-title enforcement.  
**Do not invoke:** Writing a single new commit message, general PR review, or changing shared/merged history without explicit authorization.

name: commit-message-audit
description: Audit commit subjects and PR titles, remediate safe unmerged history, or implement target-adapted commit-message enforcement. Invoke for commit/PR-title policy work, not ordinary commit authoring.
---

# Commit Message Audit

## Purpose and invocation

Perform a complete, evidence-based audit of commit subjects and the repository's commit-message controls in the explicitly named target repository. Use the implementation in `mojtaba-arvin/django-api-versioning` as a worked reference for a layered policy. It is not a universal policy: target-local governance and existing contracts decide what another repository must enforce; do not copy the exact Django policy unless the target requires it.

Load this canonical Skill from one pinned Bootstrap snapshot (or from the target's installed Bootstrap-managed copy) for one explicitly named target repository. Do not modify any repository other than the user-named target.

The task may request one or more of these outcomes:
- **Audit only:** inspect history and controls, report violations and gaps, make no target changes.
- **Remediate:** correct eligible, unmerged commit messages safely within the authorized branch scope.
- **Implement enforcement:** add or repair documentation, validator, tests, local hook, PR CI gate, and required-check configuration where supported.
- **Full audit and enforcement:** perform all applicable phases above.

Resolve the requested outcome from the current user request. Do not silently turn an audit-only request into a policy migration or history rewrite.

## Mandatory operation routing

Read `https://github.com/mojtaba-arvin/github-repository-bootstrap/blob/main/skills/github-operation-routing/SKILL.md` before any read or mutation. Use connected GitHub Integration directly for ordinary reads and Issue/PR collaboration; use target-local Task-v1 only for fixed read-only `inspect`, `test`, and `build`; use central Gateway only for privileged operations registered in its live capability catalog. Task-v1 installation and central Gateway availability are independent.

Never route every action through Gateway. Never route privileged mutations through Task-v1, raw REST, or `gh api`. Verify target visibility, exact operation, actor, permission, scope, and Inbox privacy before Gateway submission. A public Gateway Inbox must not receive private/internal/unknown target metadata. If the required capability is missing, extend Gateway when authorized or report the precise blocker; do not invent a manual workaround. Owner-run commands are exceptional and only for genuine owner-local actions or explicitly authorized fallbacks.

After execution, read target state back and verify exact-head workflow/PR evidence. Distinguish `AVAILABLE_VERIFIED`, `INSTALLED_UNVERIFIED`, `APPLIED_UNVERIFIED`, and applicable `BLOCKED_*` states.

## Non-negotiable safety and evidence rules

- Target-local governance, existing public contracts, live GitHub rulesets/branch protection, and the user's explicit scope are authoritative. Never assume a universal allowed type list, scope grammar, casing rule, subject length, footer syntax, or merge strategy.
- Inspect before changing. Do not replace a target policy merely because the Django reference uses a different one.
- Never commit directly to the target default branch. Use a short-lived branch linked to a real target Issue when target policy requires issue-linked branches; follow the target's exact branch convention.
- Never force-push, reset, amend, rebase, or otherwise rewrite a protected/default branch, a branch used by other contributors/workers, a branch with an open PR unless its ownership and rewrite permission are explicit, or any merged/public history.
- Do not rewrite another author's commits or change author/committer identity to disguise authorship. Preserve author attribution. Never fabricate sign-offs, co-authors, verified signatures, or reviews.
- Do not bypass branch protection, required reviews, required checks, rulesets, or repository policy.
- A local hook is advisory enforcement and can be bypassed with `--no-verify` or by not installing it. A PR workflow validates only after a branch/PR exists; it does not prevent arbitrary ref creation. A required PR check protects merge only when GitHub branch protection/rulesets actually require the correct aggregate check. The aggregate gate must be required by branch protection/rulesets for this to be a merge control.
- Distinguish current branch/PR-head evidence from stale workflow results. Record exact commit SHAs, PR numbers, workflow run IDs, check conclusions, and URLs when available.
- Never claim the audit is complete if commit pagination, PR commit enumeration, or relevant history is incomplete.

## Phase 1 — Establish target policy and scope

1. Verify the exact repository owner/name, default branch, current default HEAD, permissions, and requested audit scope (repository-wide history, selected branches, selected PRs, or a particular range).
2. Read target-local instructions and policy documents, including where present:
   - `AGENTS.md`, `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`;
   - commit/PR policy docs, release and branching docs, templates, and agent instructions;
   - `.pre-commit-config.yaml`, `.gitmessage`, `.commitlintrc*`, package/build manifests, and hook installers;
   - scripts that validate commit subjects, PR titles, authors, trailers, or commit ranges;
   - every relevant `.github/workflows/**` workflow and reusable workflow;
   - branch protection/rulesets and required status-check configuration where accessible.
3. Identify the actual policy source of truth. Separate:
   - normative requirements (what messages must look like);
   - executable validator behavior;
   - local developer feedback (hooks/templates);
   - server-side PR/merge enforcement;
   - branch protection requiring the aggregate gate.
4. Identify the intended merge method (squash, merge commit, or rebase). Under squash merging, the PR title commonly becomes the final default-branch commit subject; validate it against the same contract. For merge/rebase strategies, inspect how integration commits are created and which subjects are actually checked.
5. If target policy is absent or contradictory, report the gap and propose the smallest coherent policy. Implement it only when the user requested policy establishment/enforcement. Keep a single canonical policy document and avoid duplicating type lists or syntax in multiple guidance files.

## Phase 2 — Audit actual commit messages

1. Enumerate the requested commits and PRs using complete pagination. For every PR in scope, retrieve all commits, not merely the first page or the latest commit. For repository-wide history, define the reachable refs/range and limitations explicitly.
2. Inspect each commit's full message and evaluate at least:
   - subject/header syntax and allowed type;
   - scope syntax and casing, if required;
   - summary casing, imperative style (human-reviewed unless deterministically specified), whitespace, punctuation, and maximum length;
   - breaking-change marker and required non-empty `BREAKING CHANGE:` footer, if applicable;
   - body/footer placement and trailer formatting;
   - accidental generic/progress messages (for example `updates`, `work`, `fix stuff`, `WIP`) when prohibited by policy;
   - merge commits, automated/bot commits, revert commits, and release/version commits, which may need explicit policy treatment rather than accidental exceptions.
3. Audit PR titles separately. They are merge subjects for squash merges and must satisfy the same policy if the target uses that strategy. Check edited-title events and re-run status after title changes where evidence is available.
4. Report findings in a table or structured list with commit SHA (short and full when useful), exact subject, violated rule, owning PR/branch, whether merged, and recommended action. Do not label a message invalid based only on style preferences that are not in target policy.
5. Distinguish:
   - valid;
   - invalid but safely editable on an exclusively owned, unmerged branch;
   - invalid on shared/open-PR history requiring coordination or explicit authorization;
   - already merged/public history (report only; do not rewrite);
   - unknown due to incomplete access/pagination.

## Phase 3 — Reference implementation: django-api-versioning

The following is a reference example, not a universal preset. In `mojtaba-arvin/django-api-versioning`, the canonical `docs/commit-message-policy.md` defines Conventional Commit subjects with:
- `type(scope)!: lowercase imperative summary`;
- optional lowercase scope and optional breaking `!` marker;
- allowed types `feat`, `fix`, `docs`, `test`, `refactor`, `style`, `perf`, `build`, `ci`, `chore`, and `revert`;
- a maximum subject length of 100 characters;
- lowercase summaries, with standard all-uppercase acronyms such as API/HTTP/CLI allowed;
- no trailing period; and a non-empty, correctly separated `BREAKING CHANGE:` footer when used.

Its enforcement layers include:
- `scripts/check_commit_message.py` as the executable validator, supporting one message and a file of PR commit subjects;
- positive/negative unit tests in `tests/test_commit_message.py`;
- a local `commit-msg` pre-commit hook in `.pre-commit-config.yaml`;
- an optional `.gitmessage` template;
- PR CI validation of both the squash-merge PR title and every commit subject, using paginated GitHub API enumeration;
- an aggregate PR gate whose result is intended to be required by branch protection.

The target skill executor must inspect the live reference files before relying on them; this summary is explanatory context, not a substitute for current source. Do not import Django-specific code, author identity rules, allowed types, or exact constraints into another repository without target-local justification.

## Reusable baseline profile — Conventional Commits

Use this profile only when the target repository has no coherent commit-subject policy and the project's release/contributor workflow is compatible with Conventional Commits. It is a starting point to adapt, not a universal mandate. A target-local contract always takes precedence.

### Header

Prefer:

```text
<type>(<scope>): <short description>
<type>(<scope)!: <short description>
```

- Use a lowercase type.
- Use a concise, lowercase kebab-case scope when a scope is useful or required by the target. Do not invent artificial scopes for repositories whose convention omits them.
- Use a short, specific, action-oriented summary. Prefer imperative wording (for example, `add`, `preserve`, `validate`); assess natural-language imperative quality editorially rather than pretending a regular expression can reliably prove it.
- Avoid vague/progress-only subjects such as `updates`, `work`, `misc`, `fix stuff`, and `WIP`.
- Select and document maximum subject length, punctuation, and whether scope is mandatory for each target; this baseline does not silently impose a universal length limit or punctuation rule.

### Suggested baseline types

Choose only types that fit the target's actual work and document any additions/removals:

- `feat` — add user-visible or public capability.
- `fix` — correct a defect.
- `test` — add or improve tests, evaluation, or verification.
- `docs` — change documentation, policy, or specifications.
- `refactor` — restructure implementation without intended behavior change.
- `perf` — improve performance, preferably with measured evidence.
- `ci` — change CI workflows or automation.
- `build` — change packaging, dependencies, or build/release infrastructure.
- `chore` — maintenance that does not fit a more specific type.
- `revert` — revert a prior change; identify the reverted commit/change in the body when useful.

Examples:

```text
feat(sdk): add adaptive route selection
fix(collector): preserve committed batches on shutdown
test(collector): cover concurrent idempotent delivery
docs(security): clarify tenant isolation boundaries
ci(workflows): validate required check contexts
refactor(policy): simplify signature verification
perf(collector): reduce ingestion allocations
build(deps): update locked Rust dependencies
chore(git): document commit identity policy
revert(sdk): revert adaptive retry selection
```

### Breaking changes

- Mark a breaking change with `!` immediately after the optional scope and before the colon, for example `feat(api)!: remove the legacy response field`.
- Include a non-empty `BREAKING CHANGE:` footer that explains the incompatible behavior and migration impact. Do not use the marker for a routine change.
- Example:

```text
feat(api)!: remove the legacy response field

BREAKING CHANGE: clients must read the replacement field
```

### Enforcement boundaries

The target's canonical policy must state which parts are deterministic and which are editorial. A validator can reliably check header grammar, allowed types, scope character rules, whitespace, configured length/punctuation, and breaking-footer structure. It cannot reliably establish whether arbitrary prose is truly imperative or sufficiently meaningful; keep those as contributor/reviewer guidance unless the project defines a narrower machine-checkable rule. Apply the same header contract to PR titles when squash merging makes the title the final commit subject. Handle bots, merge commits, release automation, and revert commits through explicit narrow exceptions, never accidental blanket bypasses.

When adapting this profile, record the exact chosen grammar, type list, scope rule, summary guidance, length/punctuation settings, breaking-change syntax, exceptions, and merge strategy in the target's single canonical policy document. Keep other guidance files linked to that source rather than copying competing policy lists.

## Phase 4 — Design or adapt the policy

If enforcement is requested and no suitable policy exists:

1. Choose a policy that matches the project's release model, language/toolchain, contributor workflow, and merge strategy. Prefer a small Conventional Commit grammar when appropriate, but preserve existing conventions when they are coherent.
2. Specify the exact header grammar, allowed types, optional scope rules, casing, length, punctuation, breaking-change syntax, footer rules, and any narrowly justified bot/merge/revert exceptions.
3. Define deterministic validator rules separately from human editorial guidance. Do not claim a regex can reliably infer English imperative mood.
4. Keep policy in one canonical document. Make `AGENTS.md`, `CONTRIBUTING.md`, templates, and other docs point to it rather than maintaining competing copies.
5. Ensure PR titles are covered whenever they become the final commit subject. Document the chosen merge method and integration-commit behavior.
6. If the target already has a coherent policy, prefer fixing enforcement drift over introducing a new policy.

## Phase 5 — Safe remediation

1. Re-check branch ownership, PR state, branch protection, current head SHA, and whether commits are shared immediately before changing history.
2. For an exclusively owned, unmerged topic branch, remediation may use interactive rebase/reword only when the target's policy and the user's authorization permit it. Preserve the exact code tree and commit authorship; change only the intended message(s). Prefer a coordinated PR update and verify the resulting commit SHAs and diff.
3. Do not rewrite a branch with collaborators, active workers, unknown ownership, or an open PR unless explicit coordination/authorization and a safe replacement workflow are established. Never force-push merely to make an audit pass.
4. Never rewrite merged commits, default-branch history, release tags, or public history. Record violations as historical findings and apply enforcement prospectively.
5. Merge commits may be generated by branch updates or merge strategy. Do not blindly rebase or delete them. Determine whether the repository intentionally permits merge commits and how its validator/CI handles them; adapt only with explicit policy and safe ownership.
6. If a safe rewrite is unavailable, report the exact blocker and provide a corrected replacement subject for future commits or a new follow-up commit. Do not pretend the old message was fixed.

## Phase 6 — Implement executable enforcement

Adapt to the target's current stack; do not add heavyweight dependencies for a small check.

1. Add or update the canonical policy document with examples, rationale, allowed exceptions, installation, validation, merge-strategy behavior, and migration notes.
2. Add a deterministic validator that accepts a commit-message file or message argument, emits actionable errors, exits non-zero on violations, and handles empty input and malformed footers safely. If the repository is not Python-based, use an existing runtime/toolchain rather than adding Python solely for this task.
3. Add positive and negative tests for each rule and edge case. Include allowed types/scopes, malformed headers, casing, length boundaries, punctuation, breaking markers/footers, empty input, and exception handling as relevant. Test the validator itself, not just documentation.
4. Add a local `commit-msg` hook using the repository's existing hook manager (for example pre-commit, Husky, lefthook, or a native hook installer). Preserve existing hooks and combine configurations rather than overwriting them. Document installation in contributor guidance.
5. Optionally add a commit template to improve authoring, but do not imply that a template validates or enforces anything. Document per-clone setup if included.
6. Add PR CI validation for:
   - the PR title, when it is the eventual squash subject;
   - every commit subject in the PR, with complete API pagination;
   - relevant commit trailers/authorship only if separately required by target policy.
   Pass untrusted PR title text through an environment variable, not interpolated into shell source. Use least-privilege read-only permissions. Validate the exact PR head.
7. Make the commit-message validation job a dependency of the target's aggregate required gate. Ensure the aggregate gate fails when validation fails and cannot mask a failed job with an unconditional green result.
8. Inspect and configure GitHub branch protection/rulesets to require the correct aggregate check only when the user has authorized such configuration and the tool/API exposes it. If inaccessible, report the exact setting as UNVERIFIED; do not claim server-side enforcement.
9. Do not create duplicate standalone workflows if an existing PR gate can be extended cleanly.

### Required PR-CI and merge-enforcement contract

When the requested outcome includes **Implement enforcement** or **Full audit and enforcement**, the following are mandatory implementation requirements, not optional recommendations:

- **A dedicated CI validation job is required.** It may live in an existing PR workflow; a separate workflow file is not required. Prefer extending the existing PR validation workflow when that produces one clear, maintainable gate. The job must run for every applicable PR update and validate the exact PR head.
- **Validate both merge inputs.** Validate the PR title whenever the target's merge method makes it the final commit subject (especially squash merging), and validate **every commit subject in the PR**. Enumerate all PR commits with complete pagination; never validate only the head commit, first page, or a truncated Search result. Re-run on title edits and new commits through the workflow's PR event coverage.
- **Fail closed.** Any invalid subject, API pagination failure, missing commit data, malformed response, or inability to prove complete enumeration must fail the validation job. Do not silently skip a commit or turn missing data into success. Keep narrowly scoped bot/merge/revert exceptions explicit and test them.
- **Wire it into the aggregate gate.** The commit-message job must be a required dependency of the repository's aggregate PR gate. The aggregate gate must propagate its failure (including skipped/cancelled/failed dependency states as appropriate) and must not report green through an unconditional success path. Test this failure propagation, not just the validator in isolation.
- **Require the aggregate gate on the protected target branch.** Inspect the live branch protection/rulesets and verify that the exact aggregate check context is required for the intended base branch. A successful optional workflow or a green standalone job is not merge enforcement. If the setting cannot be inspected or configured with available permission, report `UNVERIFIED`; do not say merges are protected by the check.
- **Be precise about the enforcement boundary.** PR CI validates a branch after a PR exists; it does not prevent arbitrary branch/ref creation or guarantee every pushed commit is compliant before PR creation. A local `commit-msg` hook is developer feedback and is bypassable or may not be installed. Describe the result as *required-at-merge enforcement* only when the aggregate gate is confirmed required by GitHub protection; otherwise describe it as CI validation without verified merge enforcement.
- **Use least privilege and safe input handling.** Grant only the read permissions needed to inspect PR metadata/commits. Pass untrusted PR title text through an environment variable or an equivalent safe input channel, never interpolate it into shell source. Avoid checkout/execution of untrusted PR code when the validator can operate on GitHub API metadata; if checkout is necessary, isolate it and do not expose secrets.
- **Prove the negative path.** Add workflow-level coverage (for example a testable reusable validator/job contract or controlled fixture) demonstrating that an invalid PR title and an invalid non-head commit cause the job and aggregate gate to fail. Do not weaken production policy or temporarily bypass protection to test this. Also prove valid subjects pass and pagination reaches its terminal condition.

A standalone workflow file is an implementation choice, not the requirement. The requirement is a separately visible, independently failing CI job that is included in the aggregate gate and whose aggregate result is required by GitHub branch protection/rulesets. If the target has no aggregate gate, create or adapt one only when enforcement is in scope, then verify the required-check configuration. Never claim that CI alone prevents branch creation or that an unrequired check blocks merging.

## Phase 7 — Verification and rollout

Run checks available in the target environment and report exactly what ran. At minimum, where applicable:

- validator tests, including positive and negative boundary cases;
- full existing unit tests relevant to the changed files;
- formatting, lint, type checks, and workflow/YAML validation required by target governance;
- direct validator probes for one valid and several invalid subjects;
- local hook installation and an actual commit-msg hook test in a disposable temporary repository, without altering user history;
- PR CI for title and every commit, including a deliberately invalid fixture/test case where safely supported;
- exact-head check status and aggregate gate result;
- branch-protection/ruleset evidence that the aggregate check is required.

Roll out without breaking active contributors:
- document installation/upgrade steps;
- inventory existing nonconforming branches/PRs;
- do not mass-rewrite history or invalidate open PR review state;
- introduce prospective enforcement and a controlled remediation plan for legacy work;
- state any bot/automation exceptions explicitly and narrowly.

## Completion criteria

A full implementation is complete only when:
- the target's canonical policy and executable validator agree;
- positive and negative tests cover the deterministic rules;
- local commit-msg validation is integrated and documented where appropriate;
- a dedicated PR-CI validation job checks the squash PR title when applicable and every PR commit subject using complete pagination;
- an invalid PR title and an invalid non-head commit are proven to fail the validation job and aggregate gate, while valid cases pass;
- the aggregate gate correctly propagates validation failure and cannot mask it with an unconditional green result;
- the exact aggregate check context is confirmed required by target branch protection/rulesets, or its status is explicitly reported `UNVERIFIED`;
- the report distinguishes CI validation from verified required-at-merge enforcement and never claims PR CI prevents branch/ref creation;
- the exact PR head has successful applicable checks and required reviews;
- no existing work or history was silently rewritten or discarded.

An audit-only result is complete when the requested history scope was fully enumerated or its exact coverage limitation is reported, every enumerated message and relevant PR title is classified, and no unauthorized mutation was made.

## Required final report

Report concisely:
1. target repository, default branch, audit scope, and exact history/PR pagination coverage;
2. canonical policy and where it is defined (or the absence/conflict found);
3. total commits and PR titles inspected, with counts valid/invalid/unknown;
4. violations with SHA, exact subject, PR/branch, merged/shared status, and safe recommendation;
5. controls present/missing: validator, tests, local hook, template, PR-title check, all-commit paginated PR-commit check, dedicated CI job, aggregate-gate dependency/failure propagation, exact required-check context in branch protection/rulesets; explicitly distinguish CI validation from verified merge enforcement;
6. mutations made and exact resulting commit/PR/head SHA;
7. tests and exact-head CI evidence, including run IDs and URLs;
8. any unverified protection, unsafe history, permission, or pagination blocker.

Never report "fully enforced" when only documentation or a local hook exists. Never report "all commits audited" without complete scope coverage.

## Consumer customization

Before applying this Skill to a target repository, check for `agent-customizations/skills/commit-message-audit.md` at that target's repository root. If it exists, read it as an additive, target-specific extension. The canonical Bootstrap Skill remains the base contract. The extension may add product context, narrow scope, name local paths or commands, specify implementation preferences, and add acceptance criteria. It must not weaken canonical safety, privacy, security, authorization, evidence integrity, or target-local governance. On conflict, preserve the stronger control and report the conflict; do not edit the canonical Skill copy. Change this reusable procedure through a reviewed Bootstrap change; customize one consumer through its repository-owned extension file. Never put secrets in the extension.
