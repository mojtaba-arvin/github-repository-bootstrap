# Branch naming policy

## Scope

This document defines the canonical branch naming policy for the github-repository-bootstrap repository itself. It is included in consumer installations as Bootstrap documentation, but it does not automatically override a consuming repository's own AGENTS.md, governance documents, or executable branch validator.

For consumers, the most-specific target-repository policy takes precedence. The resolver accepts scripts/validate-branch-name.mjs (Node CLI: exit 0 accepts and exit 1 rejects), scripts/validate_branch_name.py::is_valid_branch_name(name) -> bool, or scripts/policy.py::validate_branch(name) -> list[str] (empty means accepted). A consumer's JavaScript validator is authoritative when present. The portable Branch Naming Skill and installed hooks resolve that contract; JavaScript validation runs with Node without a shell and fails closed if Node is unavailable or the validator exits unexpectedly. If a consumer-specific policy document exists without a supported executable validator, enforcement fails closed rather than applying this Bootstrap-only pattern.

Automated template-update planning uses a read-only, fail-closed contract. A destination may provide a versioned, destination-owned branch-policy.json (or .github/branch-policy.json) attestation v1 that declares one effective branch_pattern and preferred_branch_template, selects the exact validator path and SHA-256, and binds every other present branch-policy support, enforcement, hook, Skill, and governance-document path by SHA-256. The planner verifies the complete binding from one immutable destination tree and never executes destination Python, JavaScript, shell, workflow, or hook code. The attestation file is never Bootstrap-managed or overwritten by generic Template Updates. Without a valid attestation, the planner retains the exact pinned Bootstrap default contract or safely parses exactly one literal BRANCH_NAME_PATTERN regex from scripts/validate-branch-name.mjs, or one literal PATTERN/BRANCH_PATTERN assignment from a supported Python validator; dynamic expressions, multiple competing constants, unbound paths, stale hashes, and modified enforcement files fail closed with DESTINATION_BRANCH_POLICY_UNSUPPORTED. See docs/architecture/destination-branch-policy-attestation.md for the v1 contract.

## Canonical pattern for this repository

Every human-authored Issue branch in github-repository-bootstrap must use exactly one of these forms:

```regex
^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)/issue-[1-9][0-9]*(?:-recovery-[1-9][0-9]*)?)\n?$
```

The only non-task exception is exactly main. Slugs are deliberately prohibited so one Issue cannot create multiple competing branch names. A recovery branch may use only the explicit -recovery-N suffix.

Allowed branch types: feat, fix, test, docs, refactor, perf, ci, build, chore, audit, and quality.

Examples:
- feat/issue-123
- fix/issue-124-recovery-1
- docs/issue-125

Rejected under this Bootstrap repository policy:
- docs/issue-1005-automatic-rollout (slug is prohibited here)
- feat/issue-0 and feat/issue-01 (invalid Issue numbers)
- feature/issue-123 (unsupported type)
- fix/issue-123-recovery-0 (invalid recovery number)

## Enforcement by GitHub account capability

- On GitHub Enterprise Cloud accounts where GitHub accepts metadata restrictions, Bootstrap may install an active branch_name_pattern Ruleset. GitHub's documented metadata-rule end anchor is \n?$ for push/CLI flows.
- On personal or non-Enterprise accounts, GitHub rejects this metadata rule. Bootstrap therefore installs agent-host pre-tool hooks for supported Codex and GitHub Copilot environments. These hooks resolve the target repository's validator before checking a branch name.
- Host hooks are not GitHub-side rules and cannot protect unsupported hosts, disabled/untrusted hooks, or direct requests made outside the hooked agent runtime. On such paths the agent must follow the target repository's policy; the GitHub create/PR workflow is a last-resort read-only detector, not pre-create enforcement, and never deletes refs. Any branch deletion must use Gateway GH-005 with an exact ref/SHA and protected-ref checks.
- Gateway may independently reject invalid names on its own ref-creation path, but ordinary valid branch creation does not require Gateway mediation.
- The create-event and pull-request workflow has read-only contents permission, reports the exact rejected ref/SHA, and never deletes any branch. Branch removal is a separate Gateway GH-005 operation.

## Legacy transition

Existing branches are not automatically renamed or deleted by the policy installer. They must be reconciled through the repository's branch lifecycle process.
