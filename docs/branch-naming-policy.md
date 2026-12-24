# Branch naming policy

## Canonical pattern

Every new human-authored Issue branch must use exactly one of these forms:

\`\`\`regex
^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)/issue-[1-9][0-9]*(?:-recovery-[1-9][0-9]*)?)\n?$
\`\`\`

The only non-task exception is exactly \`main\`. No slug, Issue title fragment,
source SHA, date, session, agent name, or arbitrary suffix is permitted.

Allowed branch types are exactly: \`feat\`, \`fix\`, \`test\`, \`docs\`,
\`refactor\`, \`perf\`, \`ci\`, \`build\`, \`chore\`, \`audit\`, and \`quality\`.
\`work\`, \`agent\`, \`integration\`, and \`dependabot\` are not human branch
types.

## Stable Issue type

The branch type is derived from the type in the Issue's Conventional title and
does not change during that Issue's execution:

| Issue title type | Branch type |
|---|---|
| \`feat\`, \`enhancement\` | \`feat\` |
| \`fix\` | \`fix\` |
| \`test\` | \`test\` |
| \`docs\` | \`docs\` |
| \`refactor\` | \`refactor\` |
| \`perf\` | \`perf\` |
| \`ci\` | \`ci\` |
| \`build\`, \`release\` | \`build\` |
| \`chore\` | \`chore\` |
| \`security\`, \`research\`, \`audit\` | \`audit\` |
| \`quality\` | \`quality\` |

Do not change the Issue type after its first branch is claimed. The PR validator
checks that the branch prefix still matches the linked Issue title. Historical
machine-generated Issue titles beginning `[Bootstrap migration]`,
`[Bootstrap self-adoption]`, or `[Template update]` are read as `chore`
only to preserve old in-flight records; all new Issues must use the Conventional
title format above. A type change requires a separately reviewed migration; it
must not create a second branch for the same Issue.

## Primary and recovery refs

The primary ref is deterministic:

- Issue #123 of type \`feat\`: \`feat/issue-123\`
- Issue #456 of type \`fix\`: \`fix/issue-456\`

Only when the primary branch cannot safely be continued and a fresh execution
is genuinely required, create a numbered recovery ref with the same type:

- \`feat/issue-123-recovery-1\`
- \`feat/issue-123-recovery-2\`

A conflict, failing test, or merge conflict is not by itself a reason to create
a recovery ref. Repair the existing branch first. Choose the smallest positive
recovery number not already present in the complete ref and PR inventory.
Before creating it, read that exact ref; if concurrent creation returns
already-exists/conflict, read and reuse that same ref. Never increment the
number as a response to a create conflict. Never overwrite an existing ref.

## Validation and Issue linkage

Create or reuse one relevant open Issue first. The claim helper resolves the
type from the live Issue title:

\`\`\`bash
GITHUB_REPOSITORY=OWNER/REPOSITORY GITHUB_TOKEN=... python3 scripts/check_branch_name.py --claim-branch 123
GITHUB_REPOSITORY=OWNER/REPOSITORY GITHUB_TOKEN=... python3 scripts/check_branch_name.py --claim-branch 123 --recovery-number 1
python3 scripts/check_branch_name.py feat/issue-123
\`\`\`

The token is supplied by the normal authenticated environment; never put it
in shell history, a PR, or an Issue. PR descriptions must reference the same
Issue (prefer \`Closes #NUMBER\`). CI verifies the Issue exists, is open, is not
a pull request, the PR body links it, and the branch type matches its title.

## Enforcement boundary

The validator and PR workflow enforce names after a PR exists. They do not prevent arbitrary Git ref creation by themselves. The repository administration reconciler installs the active `canonical-branch-naming` Ruleset across all branch refs, using this exact pattern as a GitHub `branch_name_pattern` rule. The Ruleset includes `main`, permits only the canonical primary/Recovery forms above, and has no bypass actors. The installer verifies the complete ruleset by GET read-back; a missing Administration:write permission or mismatched existing ruleset is a hard failure, never success.

GitHub's create-ref operation remains the atomic claim boundary for one exact ref: concurrent attempts cannot both create the same name. The losing attempt must read and reuse that exact ref, not invent a second name. The Ruleset rejects invalid names at the GitHub ref-creation boundary; PR CI remains a second independent validation layer.

A template copy or initialization PR alone does not copy or configure repository administration. Until `bootstrap.sh --apply` completes with `APPLIED_VERIFIED` on the destination using an administrator-authorized token, creation-time enforcement remains `NOT_CONFIGURED` and must not be claimed.## Enforcement by GitHub account capability

- On GitHub Enterprise Cloud accounts that support metadata restrictions, Bootstrap may install an active `branch_name_pattern` Ruleset. The end anchor uses `\\n?# Branch naming policy

## Canonical pattern

Every new human-authored Issue branch must use exactly one of these forms:

\`\`\`regex
^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)/issue-[1-9][0-9]*(?:-recovery-[1-9][0-9]*)?)\n?$
\`\`\`

The only non-task exception is exactly \`main\`. No slug, Issue title fragment,
source SHA, date, session, agent name, or arbitrary suffix is permitted.

Allowed branch types are exactly: \`feat\`, \`fix\`, \`test\`, \`docs\`,
\`refactor\`, \`perf\`, \`ci\`, \`build\`, \`chore\`, \`audit\`, and \`quality\`.
\`work\`, \`agent\`, \`integration\`, and \`dependabot\` are not human branch
types.

## Stable Issue type

The branch type is derived from the type in the Issue's Conventional title and
does not change during that Issue's execution:

| Issue title type | Branch type |
|---|---|
| \`feat\`, \`enhancement\` | \`feat\` |
| \`fix\` | \`fix\` |
| \`test\` | \`test\` |
| \`docs\` | \`docs\` |
| \`refactor\` | \`refactor\` |
| \`perf\` | \`perf\` |
| \`ci\` | \`ci\` |
| \`build\`, \`release\` | \`build\` |
| \`chore\` | \`chore\` |
| \`security\`, \`research\`, \`audit\` | \`audit\` |
| \`quality\` | \`quality\` |

Do not change the Issue type after its first branch is claimed. The PR validator
checks that the branch prefix still matches the linked Issue title. Historical
machine-generated Issue titles beginning `[Bootstrap migration]`,
`[Bootstrap self-adoption]`, or `[Template update]` are read as `chore`
only to preserve old in-flight records; all new Issues must use the Conventional
title format above. A type change requires a separately reviewed migration; it
must not create a second branch for the same Issue.

## Primary and recovery refs

The primary ref is deterministic:

- Issue #123 of type \`feat\`: \`feat/issue-123\`
- Issue #456 of type \`fix\`: \`fix/issue-456\`

Only when the primary branch cannot safely be continued and a fresh execution
is genuinely required, create a numbered recovery ref with the same type:

- \`feat/issue-123-recovery-1\`
- \`feat/issue-123-recovery-2\`

A conflict, failing test, or merge conflict is not by itself a reason to create
a recovery ref. Repair the existing branch first. Choose the smallest positive
recovery number not already present in the complete ref and PR inventory.
Before creating it, read that exact ref; if concurrent creation returns
already-exists/conflict, read and reuse that same ref. Never increment the
number as a response to a create conflict. Never overwrite an existing ref.

## Validation and Issue linkage

Create or reuse one relevant open Issue first. The claim helper resolves the
type from the live Issue title:

\`\`\`bash
GITHUB_REPOSITORY=OWNER/REPOSITORY GITHUB_TOKEN=... python3 scripts/check_branch_name.py --claim-branch 123
GITHUB_REPOSITORY=OWNER/REPOSITORY GITHUB_TOKEN=... python3 scripts/check_branch_name.py --claim-branch 123 --recovery-number 1
python3 scripts/check_branch_name.py feat/issue-123
\`\`\`

The token is supplied by the normal authenticated environment; never put it
in shell history, a PR, or an Issue. PR descriptions must reference the same
Issue (prefer \`Closes #NUMBER\`). CI verifies the Issue exists, is open, is not
a pull request, the PR body links it, and the branch type matches its title.

## Enforcement boundary

The validator and PR workflow enforce names after a PR exists. They do not prevent arbitrary Git ref creation by themselves. The repository administration reconciler installs the active `canonical-branch-naming` Ruleset across all branch refs, using this exact pattern as a GitHub `branch_name_pattern` rule. The Ruleset includes `main`, permits only the canonical primary/Recovery forms above, and has no bypass actors. The installer verifies the complete ruleset by GET read-back; a missing Administration:write permission or mismatched existing ruleset is a hard failure, never success.

GitHub's create-ref operation remains the atomic claim boundary for one exact ref: concurrent attempts cannot both create the same name. The losing attempt must read and reuse that exact ref, not invent a second name. The Ruleset rejects invalid names at the GitHub ref-creation boundary; PR CI remains a second independent validation layer.

A template copy or initialization PR alone does not copy or configure repository administration. Until `bootstrap.sh --apply` completes with `APPLIED_VERIFIED` on the destination using an administrator-authorized token, creation-time enforcement remains `NOT_CONFIGURED` and must not be claimed. as GitHub documents for push/CLI flows.
- On personal or non-Enterprise accounts, GitHub does not accept this metadata rule. Gateway rejects non-canonical names before its own ref-creation calls; the Bootstrap `create`-event workflow deletes invalid branches immediately after creation and verifies the ref is gone.
- The create-event workflow is post-create cleanup, not server-side prevention. If strict rejection before any ref exists is mandatory for every actor, use an account/organization plan that supports metadata restrictions.

## Legacy transition

This policy is prospective. Historical refs are preserved and are not
mass-renamed or deleted. Existing PR heads created before
\`2026-12-24T05:00:00Z\` may retain the prior slug or
\`work/issue-N-execution\` form so policy rollout does not silently close or
invalidate review history. Those names are not valid for new PRs. New
human-authored branches must use the canonical form above.

## Ownership and changes

This document, \`scripts/check_branch_name.py\`, the shared helpers in
\`pending_actions.py\`, tests, and \`.github/workflows/policy.yml\` form one
contract. Update them together. The manifest records digests for Bootstrap-
managed consumers.