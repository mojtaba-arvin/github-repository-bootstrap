# Pending Work Recovery and Auto-merge Lifecycle

**Status:** Accepted implementation decision  
**Scope:** New template repositories, schema-v2 template updates, and first-time adoption of existing repositories  
**Implementation:** `.github/workflows/pending-actions.yml`, `scripts/github-repository-bootstrap/pending_actions.py`, `schemas/pending-actions-v1.schema.json`, and `scripts/github-repository-bootstrap/configure_auto_merge.py`

## 1. Problem and outcome

An agent may create a branch or pull request, leave it waiting for CI/review/merge, and continue in another conversation or repository. A later task can then create a duplicate branch or PR because the new session does not know about the unfinished work.

Bootstrap provides a cheap, read-only recovery index. Before beginning every new task, the agent reads one precomputed JSON file from a dedicated branch. It does not enumerate repository branches, search Issues, or search PRs as part of routine Preflight.

The index is a cache/read model, not an authoritative event ledger. GitHub Actions refreshes it from current GitHub state. The agent uses known entries to resume matching work and never interprets an absent entry as proof that no work exists.

## 2. Decisions

| Area | Decision |
|---|---|
| Snapshot path | `.github/agent-state/pending-actions.json` |
| Snapshot ref | Dedicated `bootstrap-agent-state` branch |
| Generator | Destination repository's GitHub Actions workflow |
| External infrastructure | None; no hosted service, webhook receiver, database, or polling server |
| Agent access | Read the exact file at the state branch; no full-repository scan |
| Refresh strategy | Rebuild current state, not append event deltas |
| Concurrency | One repository-scoped group; `queue: single`; `cancel-in-progress: false` |
| Missing/partial/stale snapshot | Continue independent work; treat absence as unknown |
| Duplicate avoidance | Reuse a matching Issue/branch/PR found in the snapshot |
| Auto-merge setting | Separate admin-authorized, read-back-verified operation |
| Per-PR Auto-merge | Enable only on the exact eligible PR; never bypass protections or required checks |

## 3. Snapshot storage

The generated file is committed only to `bootstrap-agent-state`, not to the default branch. This avoids adding machine-generated commits to normal application history and avoids requiring the state file to be merged through the project's normal PR workflow.

The state branch is created on the first successful refresh, based on the observed default-branch commit. Later refreshes add a commit to the state branch. The generator updates only the snapshot path and verifies both the resulting ref and exact file bytes after publication.

The state branch is an operational read-model branch. It is not a development branch, a source of application code, or a place for agents to write task progress. Agents must never modify it.

The agent reads:

```text
repository: OWNER/REPOSITORY
ref:        bootstrap-agent-state
path:       .github/agent-state/pending-actions.json
```

If the branch or file does not exist, Preflight records that the index is unavailable and continues with independent work. It must not silently fall back to a whole-repository search.

## 4. Snapshot contents and selection

Schema v1 contains:

- repository identity and generation time;
- observed default branch name and exact default-branch SHA;
- workflow run ID/attempt and triggering event metadata;
- every open PR returned within the configured pagination bound, including title, URL, head/base branch and SHA, draft state, merge state, review decision, aggregate check state, per-PR Auto-merge state, and linked closing Issues;
- active Issues that are assigned, linked from an open PR, or referenced by an Issue-number branch name;
- explicit per-collection pagination coverage.

An unassigned open Issue with no associated branch and no open PR is not considered active work. It remains ordinary backlog and is not included merely because it is open. No `agent:` labels or agent-specific labels are introduced.

The generator currently reads at most five pages of 100 nodes per GraphQL collection. When a collection exceeds that bound, known records are still published and that collection's `coverage.complete` is `false`. A failed API request or malformed response aborts publication; it does not replace a previously published file with an empty snapshot.

There is intentionally no global `complete` flag. Coverage is per collection. A partial list remains useful for finding known work but cannot prove that omitted work does not exist.

## 5. Refresh events and rebuild behavior

The workflow refreshes on relevant Issue, PR, review, and check-suite events; branch deletions; manual dispatch; and a periodic scheduled repair run. New branch creation and pushes to non-default branches are picked up by the scheduled rebuild (or by a subsequent PR event). The write-enabled workflow deliberately has no `push` trigger, so it never executes an untrusted workflow definition from an arbitrary feature branch. The state branch therefore cannot self-trigger a refresh.

Each refresh queries GitHub's current state. It does not replay the event payload as a delta. This makes intermediate queued events redundant when a later refresh runs successfully: the later run reconstructs the then-current state.

The schedule is a repair mechanism, not a freshness SLA. Scheduled runs also compete for Actions runner capacity. A newly created or updated issue-linked branch may therefore be absent or have an old head SHA until the next successful refresh. GitHub also suppresses `check_suite`-triggered workflow runs for check suites created by GitHub Actions. Consequently, the scheduled rebuild is the repair path that observes completion of Actions-based CI; the `check_suite` trigger is useful for eligible external check suites but is not treated as a complete CI-completion signal.

## 6. Concurrency policy

The refresh job has its own repository-scoped concurrency group:

```yaml
concurrency:
  group: pending-actions-${{ github.repository }}
  queue: single
  cancel-in-progress: false
```

This is job-level concurrency and applies only to the `refresh` job in this workflow. It does not change CI, tests, release, deployment, or other workflow concurrency unless another job/workflow deliberately uses the same group.

GitHub permits at most one running job in the group and, with `queue: single`, at most one pending job. When another matching run arrives, the older pending run is replaced by the newer pending run. The active run is not cancelled because `cancel-in-progress` is false.

This is appropriate because the job rebuilds the current state; processing every old event in order would waste runner time. `queue: max` is intended for operations where every queued execution must run, such as ordered deployments. It is not selected for this rebuildable read model.

The queue is not globally ordered by event time. GitHub documents ordering by the time a run starts waiting, and that order is not guaranteed to match dispatch/event order.

## 7. Preflight contract for agents

Preflight is required before:
- starting a new Issue, feature, or implementation task;
- switching to another repository;
- starting a distinct task after earlier messages in the same conversation.

Preflight is not merely a once-per-session ceremony. The agent must repeat the file read when the task identity or target repository changes.

Procedure:

1. Resolve the exact target repository and the task's Issue/feature identity.
2. Read `.github/agent-state/pending-actions.json` from `bootstrap-agent-state`.
3. Validate `schema_version`, repository identity, basic structure, and per-collection coverage.
4. Search the already-read snapshot in memory for the same Issue number, branch, PR, or clearly matching task.
5. If a matching open PR exists, continue from that PR and its recorded head SHA; do not create a duplicate PR.
6. If a matching Issue-linked branch exists without a PR, resume or inspect that branch; do not create a second branch for the same task.
7. If the task is present only as an active Issue, check its recorded branches/PR links before creating a new branch.
8. If no match is present, the snapshot is partial, or the snapshot is unavailable, independent work may proceed. Do not claim that absence proves no conflicting work exists.
9. Do not issue live GitHub queries to determine snapshot freshness or to search for missing prior work. The recovery path is strictly read-only Snapshot retrieval. If no matching item is present, proceed with independent work while treating absence as unknown; this design accepts that a duplicate can still occur during the Actions refresh gap.

A text contract in `AGENTS.md` and the Bootstrap Skill catalog makes this a mandatory agent instruction for supported hosts. Bootstrap cannot force every third-party agent runtime to execute a file read if that runtime ignores repository instructions; this is an instruction-level integration, not a GitHub server-side enforcement primitive.

## 8. Freshness and consistency limits

`generated_at` means when the snapshot was generated. It does not prove that no newer GitHub event exists.

The default branch SHA proves which default-branch revision the generator observed. It is not a universal activity sequence number. GitHub does not expose one monotonically increasing repository-wide identifier covering Issues, PRs, reviews, checks, and all relevant state transitions.

Most importantly, if an event has occurred but its Actions workflow has not started, an agent that only reads the previous snapshot cannot know that the event happened. No timestamp, generation counter, event count, or source marker stored in that previous file can reveal an event that has not yet been observed by the generator.

Therefore:
- the index is eventually consistent;
- Actions queue delay and runner capacity can delay refresh;
- the scheduled refresh repairs some missed/failed event paths only after it runs;
- absence from the snapshot is never a negative proof;
- independent tasks should not be blocked by stale/partial state;
- this design does not promise zero duplicate risk while new events are waiting for Actions.

Eliminating that uncertainty would require relaxing at least one constraint: permit a targeted live GitHub query, introduce an event receiver outside Actions, or accept a stronger GitHub-native event source with its own limitations. This implementation deliberately does not introduce an external service.

## 9. Auto-merge lifecycle

Repository-level `allow_auto_merge` is a GitHub repository setting. GitHub template creation, file synchronization, and adoption PRs do not copy or change this setting.

For an eligible target, the preferred control-plane operation is the configured central Gateway capability GH-024, `rest.repository.auto_merge.update`. It accepts only the boolean `allow_auto_merge`, requires `administration:write` on the exact target installation, preserves unrelated settings, and reads the requested value back before returning success. Public Gateway Inbox requests are allowed only for independently verified public targets; private/internal targets require an authorized private Gateway.

The managed `configure_auto_merge.py` helper remains an administrator fallback for destinations without an eligible configured Gateway. It verifies exact repository identity and effective repository-admin permission, changes only `allow_auto_merge` with explicit `--apply`, and reads the setting back. Run it from an authenticated `gh` session only when the central Gateway route is unavailable or ineligible:

```bash
python3 scripts/github-repository-bootstrap/configure_auto_merge.py OWNER/REPOSITORY
python3 scripts/github-repository-bootstrap/configure_auto_merge.py OWNER/REPOSITORY --apply
```

Both paths are deliberately separate from file-only initialization/adoption because the target workflow's `GITHUB_TOKEN` does not provide repository-administration permission. Neither path changes branch protection, rulesets, required checks, reviews, merge methods, secrets, or App installations.

After the repository capability is enabled, an agent may enable Auto-merge on an individual PR only when:
- the exact PR is the intended task PR;
- the repository permits the chosen merge method;
- all required checks/reviews and branch protection remain in force;
- the PR is not blocked by unresolved review threads or merge queue requirements;
- the connector/API confirms Auto-merge was enabled for that exact PR.

Enabling the repository setting alone does not enable Auto-merge on every PR. Agents must explicitly enable it on each eligible PR. They must not merge immediately as a substitute, bypass protections, weaken checks, or claim Auto-merge is active without read-back evidence.

## 10. Lifecycle integration

### New repository from the GitHub template

The workflow, generator, schema, and agent guidance are copied as template files. After the destination's initialization PR is merged and Actions is enabled, the default-branch push triggers the first refresh and creates `bootstrap-agent-state`. An eligible destination uses central Gateway GH-024 to enable repository-level Auto-merge; an administrator may use the shipped helper only when no eligible Gateway is configured. GitHub template creation itself does not copy Actions enablement or repository settings.

### Existing Bootstrap consumer update

The new workflow, generator, schema, and Auto-merge helper are `bootstrap-managed` paths with manifest SHA-256 digests. The normal immutable-source template updater proposes them in the destination PR. It does not modify destination settings. After merging the update, the workflow refreshes the state branch; the administrator can run the idempotent Auto-merge audit/apply command to repair setting drift.

### First-time adoption of an old repository

The standard-agent adoption package selects these new `bootstrap-managed` paths from the source manifest and adds them through the adoption PR. It does not overwrite project-owned files or change repository settings. Once the PR is merged and Actions is enabled, the workflow creates the state branch. The repository administrator runs the separate Auto-merge helper.

A repository with a valid schema-v2 manifest uses the updater, not first-time adoption. A supported older manifest uses the registered migration before the updater. Unknown schemas remain fail-closed.

## 11. Security and ownership

- The refresh workflow checks out only the trusted default branch; it never checks out or executes PR head code.
- The workflow token is scoped to the current repository and only the permissions needed to read Issues/PRs/check state and write the dedicated state branch.
- The generator accepts no arbitrary repository URL or branch path from Issue/PR bodies.
- The state branch is written only by the refresh workflow; agents are readers.
- Snapshot content contains public repository work metadata and no credentials, tokens, secrets, private Gateway identifiers, or user profile data.
- The Auto-merge helper changes exactly one repository setting and requires an administrator.
- Repository-owned and owner-managed files/settings remain outside normal shared-file overwrite authority.

## 12. Failure handling and acceptance

| Condition | Behavior |
|---|---|
| State branch/file missing | Preflight reports unavailable; independent work continues |
| One collection exceeds pagination bound | Publish known records with that collection marked incomplete |
| GitHub API read fails or response is malformed | Fail refresh; retain previous snapshot |
| State branch publication/read-back fails | Fail refresh; do not claim new snapshot published |
| Repository rules prevent the Actions token from writing the state branch | Fail refresh; do not bypass or weaken rules; the owner must explicitly permit the dedicated state-branch write path or accept that the index is unavailable |
| Actions run is queued/delayed | Previous snapshot remains; no freshness guarantee |
| Matching PR/branch found | Resume it; avoid duplicate creation |
| No matching entry | Do not infer non-existence; proceed only where independent |
| Auto-merge setting already enabled | Report `ALREADY_CONFIGURED` |
| Auto-merge setting disabled in audit mode | Report `NEEDS_UPDATE`, no mutation |
| Apply lacks repository admin | Fail without changing settings |
| Auto-merge setting read-back differs | Fail; do not report success |

The implementation is accepted only when policy tests pass, workflow YAML parses, the snapshot generator's unit tests pass, the consumer manifest digests match all four managed artifacts, and the reviewed PR contains the complete change set.
