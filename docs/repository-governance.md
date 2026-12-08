# Repository governance and bootstrap state

## Sources of truth

- Branch names: [branch-naming-policy.md](branch-naming-policy.md)
- Commit messages and PR titles: [commit-message-policy.md](commit-message-policy.md)
- Portable engineering contract: [Engineering Baseline v1](../policies/engineering-baseline/v1/README.md)
- Executable checks: `scripts/check_branch_name.py`, `scripts/check_commit_message.py`, and `scripts/check_pr_commits.py`
- PR aggregate gate: `.github/workflows/policy.yml`
- Agent task authorization: `.github/agent-policy.json`
- Agent task execution: `.github/workflows/agent-task.yml`
- Source pins and managed-path digests: [bootstrap-manifest.json](../bootstrap-manifest.json)
- Trust boundaries: [ecosystem-architecture.md](ecosystem-architecture.md)

## Portable engineering policy

The public policy package in `policies/engineering-baseline/v1/` defines a target-agnostic baseline for issue quality, PR quality, evidence, architecture decisions, provenance, privacy, and licensing.

The package is a policy source, not a GitHub enforcement primitive. Target repositories must consume it through a reviewed bootstrap/template integration and preserve stronger local controls. A target must not claim enforcement merely because the policy file exists. Dataset readiness remains opt-in and advisory; it must never be added to the ordinary product PR gate. Commercial export/training requires separate, explicit rights-holder authorization.

The private `commands` repository may invoke Skills to assess or migrate existing repositories, but target repositories do not need access to it and must not reference it as a runtime dependency.

## Observed GitHub baseline (2026-12-06)

- Repository: public, not archived; default branch `main`.
- Current observed HEAD: `e153b21a007a63a837a27ff2d07c10642cc0da8a`.
- GitHub reports the `main` branch as protected.
- Active ruleset `standard-main-governance` (ID `28880281`) targets exactly `refs/heads/main`, has no bypass actors, and enforces:
  - pull requests with zero required approving reviews;
  - resolved review threads;
  - required linear history;
  - deletion and non-fast-forward protection;
  - strict required status check `PR gate`.
- Repository merge settings: squash enabled; merge commits and rebase disabled; delete branch on merge enabled; auto-merge disabled.
- Discussions are enabled.
- Final push policy run `47686864139` succeeded on the current main HEAD `e153b21a007a63a837a27ff2d07c10642cc0da8a`.
- The exact PR head for the evidence-recording PR had `PR gate` run `47686819588` succeed at `3755950e42b646c09d6aaf1cf7804c780469d5ce`.
- Gateway test run `47686667308` succeeded at `bbf7d61c8c5a03c432f683eccf84252f58c5f35b` and passed all 22 unittest cases; inspect run `47686670657` succeeded at the same target SHA.
- Classic branch-protection details and Actions permission endpoints are not readable through the connected GitHub integration. Their independent state remains `UNVERIFIED`; the active ruleset, task job read-only permissions, and successful Actions runs are verified separately.

## Owner settings bootstrap

The authenticated owner script is separate from task-v1. It uses the owner's existing `gh` authentication, verifies the numeric owner identity, requires an exact successful PR check on an eligible PR head, applies only the documented repository baseline, and reads settings back. It does not create PATs, App credentials, repository secrets, or cross-repository execution paths.

The script is not executed by merging a PR. Its `--apply` mode requires an explicit local owner invocation. Do not use the read-only Gateway task runner to perform administrator writes.

## Honest states

- A ruleset is considered active only after reading its full definition and verifying target, enforcement, bypass actors, required PR/check rules, and effective merge settings.
- Gateway execution is considered verified only after the target workflow validates the actor/request, checks ancestry, executes the target-owned script, and the exact run is read back.
- Classic protection and Actions token settings remain separately `UNVERIFIED` where the connector does not expose authoritative read-back.
- The manifest is evidence, not an authorization source. GitHub permissions and active rulesets remain the enforcement boundary.
