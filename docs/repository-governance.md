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

The public policy package in `policies/engineering-baseline/v1/` defines a target-agnostic baseline for issue quality, PR quality, evidence, architecture decisions, provenance, privacy, and licensing. The root repository is the reusable GitHub template and carries the canonical public policy package under `policies/engineering-baseline/v1/`. New repositories receive these files through GitHub's Use this template flow with a fresh Git history. The destination owner must configure its own trusted actor IDs and GitHub settings; Issues, PRs, rulesets, Actions secrets/variables, App installations, Projects, and releases are not copied.

The package is a policy source, not a GitHub enforcement primitive. Target repositories consume it through policy-aware agent instructions and issue/PR templates, with optional validators added only where the target has a real enforcement mechanism. Preserve stronger local controls. A target must not claim enforcement merely because the policy file exists.

Dataset readiness remains opt-in and advisory; it must never be added to the ordinary product PR gate. Commercial export/training requires separate, explicit rights-holder authorization.

The private `commands` repository may invoke Skills to assess or migrate existing repositories, but target repositories do not need access to it and must not reference it as a runtime dependency.


## Using this repository as a template

1. Select **Use this template → Create a new repository** on this repository.
2. Choose a Personal or Organization destination; both are supported.
3. Set the destination repository's numeric trusted actor IDs in `.github/agent-policy.json`. The shipped default is empty and rejects task requests until the owner explicitly configures it.
4. Review `bootstrap-manifest.json`: replace the source repository identity with the new destination identity, preserve immutable source pins, and reset verification evidence until the new repository is independently checked.
5. Enable Actions and review allowed actions/workflow permissions.
6. Run `scripts/github-repository-bootstrap/bootstrap.sh owner/name` in audit mode. Apply settings only after the exact required check is successful on the PR head.

GitHub copies files, not repository administration state. The destination must separately configure rulesets, branch protections, Actions settings, secrets, variables, environments, App installations, collaborators, Projects, and any external CI services. No Organization is required; Organization-specific capabilities remain optional.
