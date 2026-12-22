# Gateway automation commit-identity contract v1

This contract is an optional, owner-controlled authorization layer for Gateway operations that ask GitHub to create an automation-authored commit on an existing pull request (currently the Gateway GH-020 update-branch operation). It is separate from Bootstrap Task-v1 trusted actors, the maintainer's human commit identity, and Bootstrap Template Update Apply.

## Policy files

A target repository that wants to permit Gateway-authored update-branch commits must expose both of these files on the PR's live base branch:

- `COMMIT_IDENTITY.md`: human-readable owner policy. It must explicitly document the `allow-automation-commits` PR label and identify `scripts/check_commit_identity.py` as the enforceable validator.
- `scripts/check_commit_identity.py`: a static, reviewable validator containing a literal top-level `AUTO_LOGINS = {...}` set. Gateway reads this declaration without executing the target's script.

Example validator declaration (the repository owner must review the actor before adding it):

```python
AUTO_LOGINS = {"mojtaba-repository-automation[bot]"}
```

The login above is the current Gateway App bot identity in this installation. Other Gateway installations may use a different bot login; never copy this value blindly. The exact actor must be verified against the installed App and the target policy.

## Two independent authorization gates

Gateway permits the update-branch mutation only when both conditions are true:

1. The exact Gateway bot login is present in the base branch's literal `AUTO_LOGINS` set.
2. The target PR carries the exact `allow-automation-commits` label.

The allowlist is a repository-wide policy declaration. The PR label is a per-PR opt-in. Neither substitutes for the other. The label must be applied by an authorized target maintainer; automation must not add it on the owner's behalf.

## Ownership and Bootstrap behavior

- `COMMIT_IDENTITY.md` is owner-managed destination policy. Bootstrap adoption and Template Update must preserve it and must not overwrite it with an upstream default.
- Bootstrap may publish this contract, validate the syntax of a supplied policy in an explicitly requested audit, and report a missing/invalid policy as a compatibility finding. It must not add a bot to `AUTO_LOGINS`, add the PR label, or relax branch protection/rulesets.
- A missing `COMMIT_IDENTITY.md` means no explicit commit-identity policy is present; Gateway's documented behavior is distinct from an incomplete or malformed policy. Do not silently convert one state into another.
- The maintainer's human author name/email and AI-assistance disclosure are independent of the Gateway bot's author identity. Do not replace a human author with a bot or fabricate a DCO sign-off.

## Required failure reporting

Preview/audit output should distinguish: policy absent; policy file unreadable/invalid; missing validator; validator declaration absent or non-literal; bot login not allowlisted; and PR opt-in label absent. A deterministic rejection must identify the exact missing gate and the owner action required. It must never suggest broadening permissions as a substitute.

## Security invariants

- No target script is executed to determine whether it authorizes Gateway.
- No target policy or PR label is mutated by a read-only preflight.
- No automatic retry occurs after a deterministic policy rejection.
- The live base branch, not the PR head, is authoritative for the validator contract.
- A PR's label is checked on the exact PR whose head would be updated.

## Relationship to Bootstrap Template Update

Template Update creates or advances an issue-linked PR through its own reviewed Preview/Apply contract. GH-020 is a separate operation that asks GitHub to update an existing PR branch. Do not conflate their permission or lifecycle requirements. A successful Template Update Preview is not proof that GH-020 is authorized.