# Agent guidance

## Public Agent Skills

- The canonical public Skill packages are stored in [.agents/skills/](.agents/skills/) and indexed by the [Skill catalog](.agents/skills/README.md).
- .agents/skills/ is the native project discovery path for OpenAI Codex and is supported by documented Copilot surfaces. Other hosts have different native paths; see [Agent Skill Host Compatibility](docs/architecture/agent-skill-host-compatibility.md). Do not assume one path is native to every host.
- Keep Skill packages, supporting references/assets, catalog entries, and manifest digests synchronized in one reviewed change.
- Do not add private prompts, private orchestration, or consumer-specific implementation details to public Skills. Consumer customization remains repository-owned and additive.
- Preserve target-local governance and stronger controls.

### Discovery and invocation

1. Start with the Skill catalog at .agents/skills/README.md. Do not rely on conversation memory, previous prompts, or private tooling.
2. Load only a Skill whose explicit trigger matches the current task. Catalog categories are navigation aids, not instructions to execute every Skill.
3. **Routine GitHub collaboration:** use the connected GitHub integration for supported reads, Issues, PRs, comments, and ordinary collaboration. Do not load the full GitHub Operation Routing Skill before every routine action.
4. **Privileged repository administration or unsupported operations:** verify the exact configured Gateway, target eligibility, registered capability, required permission, and privacy boundary. Read [Gateway operation routing](docs/gateway-operation-routing.md) before the privileged operation. Load the [GitHub Operation Routing Skill](.agents/skills/github-operation-routing/SKILL.md) when route selection is privileged, unsupported by the direct integration, crosses execution surfaces, or is ambiguous. Never substitute task-v1, raw API, CLI, or another repository's workflow for a missing privileged capability.
5. Load [Engineering Standards](.agents/skills/engineering-standards/SKILL.md) when defining or evaluating non-trivial engineering requirements, Issues, PRs, architecture, provenance, security, or licensing. Do not load it for every routine edit.
6. Load [Engineering Evidence](.agents/skills/engineering-evidence/SKILL.md) when planning acceptance, verifying completion, making test/release claims, or assembling traceability. Do not require a separate evidence artifact for every trivial change.
7. Before applying a specialist Skill to a consumer repository, read its optional agent-customizations/skills/<skill-id>.md extension if present. Never edit Bootstrap-managed Skill content in a consumer.
8. Treat the Skill files present at the checked-out Bootstrap commit as one immutable snapshot. Use the full 40-character lowercase Bootstrap source SHA and the manifest's per-file SHA-256 digests. Never silently follow a floating main URL for a controlled update.

The catalog is the discovery index; it does not mean all Skills execute on every task. Shared contracts and detailed references are loaded only at the stage where their triggers apply.

## Pending work recovery and PR Auto-merge

Before every new Issue/feature/task and every repository switch, use GitHub Connector to search for the single open Issue matching `repo:OWNER/REPOSITORY is:issue is:open label:bootstrap:state`, then fetch and validate its title, label, v2 body marker, repository identity, and schema. Match the task against recorded PR numbers, head branches/SHAs, Issue numbers, and Issue-linked branches before creating a new branch or PR. Inspect `relationship_status`: resume exact recorded work only when it is `matched`; when `ambiguous`, do not choose a branch/PR arbitrarily or create another execution item for that Issue; when `unknown`, do not infer absence or start duplicate work for that Issue; when `unmatched`, assignment alone is not proof of execution and normal Issue/branch preflight still applies.

For every new Issue-backed task, the canonical identity is `OWNER/REPOSITORY#issue-N`.
The one primary ref is `<type>/issue-N`, where type is derived from the
Conventional Issue title by the [branch naming policy](docs/branch-naming-policy.md).
The Issue type must not change after its first claim. Only a genuinely
unrecoverable primary branch may be replaced by `<same-type>/issue-N-recovery-K`;
resolve the smallest unused positive K from complete ref/PR inventory. Repair
conflicts and failing CI on the existing branch instead of creating Recovery
branches. Read `claim_status`: `claimed` means resume the recorded branch/PR;
`ambiguous` or `unknown` means stop for that Issue; `unclaimed` permits a claim
only after all three snapshot collections are complete and normal Issue preflight
is satisfied. Before creating a ref, GET that exact ref and check open PR heads
for the same head/base. If it exists, reuse it; never create an alternative
name. If absent, create it from the exact current default-branch SHA. GitHub's
create-ref operation is atomic: if a concurrent attempt returns
already-exists/conflict, GET the exact same ref again and resume it; never
increment K, overwrite a ref, or try another name. Before creating a PR, query
the exact head/base pair; on conflict, read again and reuse exactly one match.
Do not treat a partial, stale, missing, or unknown snapshot as proof of absence.
For legacy issue-linked names, resume the one unambiguous recorded ref; multiple
branches/PRs are ambiguous and prohibit a new claim.

The state Issue is a compact, eventually consistent read model. Its `status` values are `active`, `stale`, `orphaned`, or `unknown`; `claim_status` independently records `claimed`, `unclaimed`, `ambiguous`, or `unknown`. Assignment alone is never active execution. A closed Issue with a surviving execution branch or open PR is `orphaned`, not safe to delete. Do not enumerate the backlog or scan all branches/PRs to check freshness or search for missing prior work. Missing, stale, partial, or unavailable state must not block independent work; an absent entry is never proof that no matching work exists. The workflow is the canonical writer. Agents may read the state Issue but must not edit its body, title, label, assignees, or state.

When a PR is created, enable Auto-merge on that exact PR when the repository-level capability is enabled, the chosen merge method is supported, and the repository's required checks/reviews/protections remain intact. Repository-level enablement does not enable Auto-merge on each PR. If the setting is disabled, use the documented administrator-only `configure_auto_merge.py` helper with explicit admin authorization; do not alter repository settings through an ordinary task workflow. Never bypass protections or merge directly to simulate Auto-merge.

## Repository contribution contract

- Read `docs/branch-naming-policy.md`, `docs/commit-message-policy.md`, and `docs/repository-governance.md` before creating branches, commits, or pull requests.
- Before creating any human-authored task branch, load `.agents/skills/branch-naming/SKILL.md` and derive the exact `<type>/issue-N` name from a real open Issue in this repository. Do not add a slug or invent a recovery suffix. The Skill and `docs/branch-naming-policy.md` are authoritative; do not assume a local shell exists merely because the agent can use GitHub tools.
- Bootstrap installs pre-tool hooks for supported Codex and GitHub Copilot hosts. They inspect actual branch/ref-creation tool arguments and deny invalid names before the tool executes. If a hook denies a request, correct the name and retry; never bypass the hook through another transport. On hosts without repository command-hook execution, follow the Skill manually and do not claim that a hook ran.
- **Mandatory pre-creation gate:** before invoking any operation that creates a commit—local Git, GitHub Connector, Gateway, REST/GraphQL API, automation, or another transport—validate the exact proposed full commit message with this repository's canonical validator (`python3 scripts/check_commit_message.py --message "..."` or `--file <message-file>`). For API-created commits, run the validator in the agent's available execution environment before calling the API; local hooks do not run on API paths. If the validator cannot be run, its result is non-zero, or the exact final message differs from the validated message, STOP: do not create the commit and do not continue to push, update a PR, or merge.
- After creating commits, enumerate and validate every new commit message on the working branch before any PR create/update. Before creating or updating a PR, validate its exact title and every commit subject in the complete PR commit list using the target validator. Repeat after any title/head change. A post-creation or CI check never substitutes for the pre-creation gate.
- Install the local hook with `python3 scripts/install_git_hooks.py`; hooks are additional developer feedback only, never the required gate.
- Open a pull request against `main`, include `Closes #NUMBER` in its body, and use a compliant Conventional Commit title. The PR workflow validates the branch name, Issue linkage, title, every commit subject, and policy tests.
- Do not rewrite shared or merged history, force-push, bypass rulesets, weaken checks, or fabricate review/CI evidence.
- Keep documentation and code in English.

## GitHub operations and repository-local execution

Choose the execution path by operation class **before inspecting the direct connector's available action list**; do not treat the direct connector, task-v1, and central Gateway as interchangeable. A missing direct connector action for a privileged operation is not evidence that the operation is unavailable; it is a routing signal to inspect the configured Gateway. Never stop, report a tooling blocker, or select a direct API/CLI fallback until the configured Gateway's live registry, target eligibility, and exact operation have been checked.

**Gateway transport invariant:** a dedicated Gateway tool/action, MCP server, or standalone runtime is not required. When ordinary authenticated GitHub Issue create/read operations are available, use them to submit one typed request Issue to the exact configured Gateway Inbox and read the correlated preview/result. The Gateway's protected Actions workflow and GitHub App—not the agent's direct connector mutation—execute the privileged operation. A missing direct privileged connector action is not a tooling blocker. Only the absence of the required Issue transport itself, or a failed privacy/authorization/capability preflight, can block this route.

- **Routine GitHub collaboration:** use the connected GitHub integration for ordinary Issue/PR reads, comments, labels on Issues/PRs, and other routine operations it supports.
- **Privileged repository administration:** check the live central Gateway capability catalog and exact operation registry first. When the user explicitly requests Gateway, or the exact privileged operation is registered and the target is eligible, use the central Gateway Issue Inbox—even if the connected integration exposes a similar mutation. Do not silently substitute a direct connector mutation, raw API call, or owner CLI command. Examples include guarded branch/ref deletion, repository metadata/template flags, rulesets, milestones, Environment lifecycle, and workflow dispatch.
- **Missing Gateway operation:** report the exact missing operation. If the user has authorized extending Gateway, implement and test the bounded central capability; do not emulate it through task-v1 or install a target-local privileged workflow. A direct integration fallback is allowed only when Gateway is ineligible and the user has not required Gateway for that operation, or the user explicitly authorizes that fallback.
- **Repository-local execution:** for inspection, shell, build, and test execution, use this repository's target-local task-v1 workflow when Actions are enabled. First read `.github/agent-capabilities.md` and verify `.github/agent-policy.json` and `.github/workflows/agent-task.yml`; submit only the strict task-v1 envelope to a non-PR Issue or Issue comment, using an enabled fixed task type and an immutable target commit SHA that contains its task script. The task allowlist is exactly `inspect`, `test`, and `build`; the workflow runs inside this target repository's own Actions context with `contents: read` and no secrets. Wait for and verify the exact target Actions run, request ID, target SHA, and result before reporting completion.

The standard initialization path is Gateway-orchestrated. The agent must submit the initialization request through the configured central Gateway Issue Inbox; do not ask the user to run the local initializer or manually dispatch the destination workflow. Gateway authenticates the human Issue author, verifies the effective `admin` permission on the exact target with the collaborator-permission endpoint (`Metadata: read`), and dispatches the destination-owned `.github/workflows/initialize-template.yml`. The destination independently verifies the fresh permission Issue and dispatch Issue from the same human, Gateway-injected source Issue number and actor identity, current trusted-actor policy, effective `admin` result, both successful Apply runs, exact target run/SHA, Gateway App slug against `github.actor`/`github.actor_id`, target visibility, and default-branch SHA before enrolling the human actor and creating an issue-linked PR. Gateway orchestrates; the initializer executes on the target's own Actions Runner. The local CLI initializer is emergency fallback only.

The target-local task-v1 workflow checks out pinned public Gateway parser code only; it is not the central Gateway Issue Inbox and does not send task payloads to that public service. Initial template enrollment is different: it is Gateway-orchestrated and requires the Gateway App to be installed on the destination. The reusable template ships with an empty trusted actor allowlist. The Gateway verifies the initiating human's effective `admin` permission for Personal or Organization-owned destinations and dispatches the destination workflow. The target verifies the Gateway result and exact App identity; never enroll `github-actions[bot]` as the human actor. Additional actors are added or removed through a PR that updates the policy and manifest allowlists together and is authored by a GitHub `OWNER` account or a bot PR with a verified successful Gateway-dispatched initialization run. Trusted actors gate Task-v1 execution only, not ordinary agent-assisted development, GitHub collaboration, or PR merging.

### Central Gateway privacy and authorization

Use the operator's configured Gateway instance and App; never silently fall back to the public upstream. Independently verify the exact Gateway repository and target visibility before creating a request. The public Gateway Inbox accepts only positively verified public targets. Never submit private, internal, or unknown target identifiers or operational data to a public Gateway; use an authorized direct integration or a private operator-owned Gateway fork with its own App. Verify that the exact target is installed and the operation-specific App permission is granted. Organization Projects (GH-018) is optional and central-only; it requires Organization Projects permission and a target repository owned by the same Organization as the Project.

Router and CircleCI are optional capacity paths; GitHub Actions remains the default. Do not introduce a mandatory standalone runtime or external hosted service. Do not create PATs, App credentials, write tokens, custom task scripts, project-specific workflow variants, or cross-repository execution paths for repository-local tasks. If a release is requested, do not submit it as task-v1 or run an interactive release command through a generic task. First verify the separate release capability, protected release policy/workflow, exact source SHA, approval requirements declared by that release workflow, tag protection, and read-back contract. If the canonical privileged release implementation is absent, report RELEASE_NOT_IMPLEMENTED and do not attempt a write.

If Actions are disabled or unavailable, report that exact blocker; continue only connector-supported routine GitHub operations and central Gateway operations whose own protected Gateway workflows are available. Never execute repository code in another repository as a fallback.


## Executable central Gateway routing

For the complete ChatGPT/GitHub Connector procedure and GH-005 request contract, read [Gateway operation routing](docs/gateway-operation-routing.md) before any privileged operation. This is required agent guidance, not optional background reading.

Important distinctions:
- The installed target-local task-v1 workflow is only read-only inspect/test/build execution. It cannot delete refs or perform privileged administration.
- The central Gateway Issue Inbox is an execution path, not a required dedicated ChatGPT integration. **No Gateway-specific tool, MCP server, or connector is needed** when the authenticated GitHub integration can create and read Issues: submit the typed request Issue to the exact configured Gateway repository and read its correlated result. GitHub Actions and the Gateway App perform the privileged operation. The absence of a direct connector mutation is a routing signal to use this Issue Inbox, never evidence that Gateway is unavailable.
- Resolve the exact operator-configured `GATEWAY_REPOSITORY=OWNER/REPOSITORY`; never guess or silently select upstream. If no locator is available, stop before creating an Inbox Issue and ask for the locator.
- Use the active GitHub integration to verify Gateway and target repository metadata, including actual visibility, before any Inbox write. A public Gateway may receive only positively verified public targets.
- Confirm the exact operation in the configured Gateway's live capability catalog and `gateway/api_contract.py`. For guarded branch deletion the operation is `rest.refs.delete` (GH-005), not a direct connector call or task-v1 request.
- Create one request Issue in the configured Gateway Inbox, then read the correlated preview/result comments and verify the target read-back. Issue creation or dispatch is never success evidence.
- The Gateway App must be installed on the exact target with the operation's minimum permissions. App credentials remain only in the Gateway repository; never create target secrets or privileged target workflows.


## Issue lifecycle decisions

Before creating, splitting, retaining, closing, or deferring Issues, apply the public [Issue Lifecycle Policy](policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md) against the live target repository. Treat it as a decision procedure, not a universal label, branch, or release policy; target-local governance and stronger controls remain authoritative. Do not duplicate or replace this public policy with a private-tooling dependency.
