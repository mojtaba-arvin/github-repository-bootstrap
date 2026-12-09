---
name: bootstrap-adoption
description: Retrofit Bootstrap-managed capabilities into an existing non-template repository using a read-only Preview and a verified issue-linked PR through the authenticated GitHub integration.
---

# Bootstrap Adoption

## Trigger
Load when the user asks to add, retrofit, or adopt GitHub Repository Bootstrap capabilities into an existing repository not created from the Bootstrap template. Do not use for new template creation, schema-v2 routine updates, schema-v1 migration, or standalone installation of one Skill.

## Mission
The agent is the direct GitHub Connector adapter: it orchestrates the authenticated integration's typed repository, Git-object, Issue, and PR operations. No destination clone, local GitHub CLI, package installation, PAT, or target-side secret is required.

Canonical behavior is owned by `scripts/github-repository-bootstrap/adoption.py`, `adoption_apply.py`, and `adoption_contract.py`. Follow [the adoption architecture](../../../docs/architecture/bootstrap-adoption-architecture.md) and [execution contract v1](../../../docs/architecture/adoption-execution-contract.md). The CLI is optional. Gateway is separate and must not be claimed available unless its capability is registered and live-verified.

## Authority and invariants
- Resolve one exact target; obey its AGENTS.md, security, branch, PR, and governance rules.
- Pin one full lowercase 40-character Bootstrap source commit SHA for the entire operation.
- Preview is read-only. Apply requires explicit user authorization.
- Never write the target default branch, force-update refs, bypass governance, auto-merge, weaken checks, or mutate settings, secrets, variables, environments, App installations, collaborators, rulesets, or branch protection.
- Never request PATs, App private keys, installation tokens, or secret values.
- Use only typed operations exposed by the authenticated GitHub integration. If a required operation/permission is missing, stop before mutation; do not improvise arbitrary REST/GraphQL or shell execution.
- Never send private, internal, or unknown target identifiers/metadata to a public Gateway Inbox.

## Preflight
1. Read target metadata, visibility, archived/disabled state, default branch and exact head SHA. Read AGENTS.md and target branch/PR rules.
2. Read target `bootstrap-manifest.json` at that SHA: absent => Adoption; schema v1 => registered migration; valid v2 => existing template-update route; invalid/unknown future schema => fail closed.
3. Resolve Bootstrap `main` once to a full commit SHA. Read the manifest, manifest schema, compatibility matrix and its schema at that exact SHA; validate them.
4. Check target branch naming policy and required PR checks. Never assume Bootstrap's branch policy applies.

No target writes during preflight or Preview.

## Preview
1. Select only `desired_state.managed_paths` entries owned by `bootstrap-managed` for `standard-agent`.
2. Exclude these template-creation-only paths and set their destination manifest entries to `{"owner":"repository-owned"}`:
   - `.github/workflows/initialize-template.yml`
   - `scripts/github-repository-bootstrap/initialize-template-ci.sh`
   - `scripts/github-repository-bootstrap/initialize_template.py`
   - `scripts/github-repository-bootstrap/gateway_attestation.py`
   - `scripts/check_trusted_actor_policy.py`
3. Read selected source blobs at the pinned SHA; verify SHA-256 against source manifest and accept only regular modes `100644`/`100755`.
4. Read the destination tree at the exact base SHA for selected paths plus `bootstrap-manifest.json` and `AGENTS.md`. This is a bounded candidate-path inventory; never enumerate/rewrite unrelated application files.
5. Classify each managed path: absent => create; identical bytes and mode => adopt-identical/no write; differing bytes/mode, symlink, binary/unreadable blob, gitlink, or unsafe parent => BLOCKED. Preserve target-owned and owner-managed paths.
6. Plan AGENTS.md additively using the exact markers/guidance in `adoption.py`: create if absent; append only the catalog pointer if no pointer/markers exist; no-op if it already references `.agents/skills/README.md`; block partial/conflicting markers or unreadable/non-UTF-8 content.
7. Build the target-specific manifest exactly as `build_adopted_manifest` in `adoption_apply.py`: set target repository/default branch/profile and creation method `adopted-existing-repository`; clear `bootstrap` and `gateway`; set trusted actors empty; reset verification to `NOT_VERIFIED`; record immutable source/base provenance; set distribution to existing-repository adoption, observed state `NOT_OBSERVED`, exact applied operations and empty migration history; retain selected managed paths/digests; mark excluded paths and AGENTS.md repository-owned; never copy source-owner digests for owner-managed/repository-owned files.
8. Validate the destination manifest against the pinned schemas/matrix.
9. Build the canonical plan document from `adoption_contract.py`; SHA-256 canonical UTF-8 JSON (sorted keys, compact separators, no NaN/Infinity). Bind target, default branch, destination base, source SHA, profile, sorted operations, ownership and conflicts; exclude timestamps/transport metadata.
10. Show target/base SHA, source SHA, profile, create/adopt-identical/preserved/conflict counts, all conflicts, exact changed paths and plan digest when READY. State explicitly that no writes occurred.

Preview creates no Issue, branch, ref, commit, PR, workflow run, or setting change. Any conflict => BLOCKED; never Apply.

## Apply (only after explicit authorization)
1. Re-read target metadata/default branch; it must equal Preview. Re-read manifest (still absent), source reachability and all relevant bytes/modes. Recompute plan/digest; exact match required.
2. Create/reuse tracking Issue with marker `bootstrap-adoption-source:<source-sha>:destination:<base-sha>:profile:standard-agent`, title `[Bootstrap adoption] Add shared baseline (<source-sha-12>)`, and source/base/profile/path details.
3. Use target branch policy; canonical name when allowed: `chore/issue-<issue-number>-bootstrap-adoption-<source-sha-12>`.
4. If branch exists, inspect it; never overwrite. Reuse only if sole parent is exact Preview base, all planned paths/modes/digests match, and its open PR links the Issue with exact base/head. Otherwise PARTIAL/BLOCKED.
5. Create blobs, then one Git tree based on the exact base tree. Include only create paths, AGENTS.md if create/append, and destination-specific manifest. Omit adopt-identical/preserved paths.
6. Create one commit with the Preview base as sole parent and message `chore(bootstrap): adopt baseline from <source-sha-12>`.
7. Re-read default branch before creating a new ref; if moved, stop. Create branch ref without force. Re-read before PR creation; if moved, retain branch for inspection and report STALE_DESTINATION.
8. Open one PR to the exact default branch; include `Closes #<issue-number>`. Never merge.
9. Read back PR base/head, commit parent, changed filenames, modes, every changed-file SHA-256, destination manifest and additive AGENTS.md. APPLIED only after all checks pass.

## Retries and results
- Issue without verified PR is not APPLIED; branch without verified PR is PARTIAL.
- Never blindly retry ambiguous writes. Inspect marker, branch, parent/tree, PR, source/base pins and digests first. Reuse only an exact match; never overwrite divergent work.
- If base moved, rerun Preview; never rebase/carry the old plan.
- Results: READY, BLOCKED, STALE_DESTINATION, PARTIAL, APPLIED, ERROR. A dispatch, Issue, branch or unverified PR is never APPLIED.
- Report source/base/head SHAs, Issue/PR links, changed paths, exact-head CI and read-back. State that PR remains unmerged.

## Consumer customization
Check `agent-customizations/skills/bootstrap-adoption.md`; if present, load it under the [Consumer Skill Customization Contract](../../../docs/architecture/skill-customization.md). It may narrow scope/add criteria, never weaken invariants.
