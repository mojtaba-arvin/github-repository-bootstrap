# Semantic version tag governance

New repositories initialized from this template receive a repository-level tag ruleset named `protected-semver-tags`.

The ruleset applies only to `refs/tags/v*` and requires all three GitHub tag controls:

- creation protection;
- update protection;
- deletion protection.

The configured Gateway GitHub App is added as an Integration bypass actor with `always` mode. Its App ID is read from `bootstrap-manifest.json` (`gateway.app_id`); the bot user ID is not interchangeable with the GitHub App ID. The existing RepositoryRole:admin bypass is retained. No other actor is added, removed, or broadened.

The initializer is audit-only by default. Applying repository settings still requires `--apply`, an exact verified PR-head SHA, and a successful required check on that SHA. Existing rulesets with conflicting scope, enforcement, or mandatory protections are rejected rather than overwritten. Existing bypass actors are preserved when the Gateway App actor is added. Every mutation is followed by a GET read-back of the complete tag ruleset.

This is a repository-level ruleset, not a branch-protection exception. It does not change the main-branch ruleset, tag naming outside the `v*` namespace, or permissions of other integrations.
