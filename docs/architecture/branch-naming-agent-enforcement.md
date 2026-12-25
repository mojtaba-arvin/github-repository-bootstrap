# Agent branch-name enforcement

## Purpose

The branch naming policy must be applied before an agent asks GitHub or Git to create a branch. A PR check or a GitHub create event happens after a ref exists and cannot prevent the original create request.

## Target policy resolution

The enforcement layers must use the same policy resolver:

1. If the target repository contains scripts/validate_branch_name.py, load its is_valid_branch_name(name) function and treat it as authoritative.
2. If a target-specific governance document exists under docs/governance/branch-naming.md or docs/governance/branch-naming-policy.md but the executable validator is missing, fail closed. Do not guess and do not fall back to Bootstrap's pattern.
3. Only when no target-specific validator or governance document exists, fall back to the Bootstrap default scripts/check_branch_name.py.

scripts/branch_name_policy.py implements this resolution. It validates that the selected callable returns a bool and converts import/runtime failures into BranchPolicyError. A malformed or unavailable consumer validator must block pre-tool creation and must never trigger post-create deletion.

For github-repository-bootstrap itself, docs/branch-naming-policy.md and scripts/check_branch_name.py remain authoritative. The Bootstrap default no-slug pattern is not automatically imposed on consumers.

## One resolver, three enforcement layers

- docs/branch-naming-policy.md defines the policy for this Bootstrap repository. A consumer's more-specific local governance document takes precedence.
- .agents/skills/branch-naming/SKILL.md teaches the agent to read the target repository policy and use its executable validator before selecting a name.
- scripts/branch_name_policy.py resolves the target validator or the Bootstrap fallback. scripts/agent_branch_name_hook.py adapts that result to supported host pre-tool events; scripts/enforce_branch_name.py uses the same result for post-create cleanup.

A consumer validator must export is_valid_branch_name(name: str) -> bool from scripts/validate_branch_name.py. A custom validator that exists but cannot be imported, lacks the callable, raises, or returns a non-bool result is a policy error. Fail closed without creating or deleting a ref.

## Installed host adapters

| Host | Installed configuration | Coverage and trust boundary |
|---|---|---|
| OpenAI Codex CLI / local IDE integration | .codex/hooks.json | PreToolUse checks supported tool calls, including MCP calls and Bash. Project hooks load only for a trusted project; users must review/trust the hook definition. |
| GitHub Copilot CLI and Copilot cloud agent | .github/hooks/branch-name-enforcement.json | preToolUse checks tool calls in the local CLI and the cloud agent sandbox. |
| Claude Code / ChatGPT hosted connector | Not installed automatically | Claude requires a native .claude/skills/ installation and managed settings; ChatGPT hosted GitHub tools do not execute repository-local command hooks. |

The hook examines actual tool arguments for recognized branch/ref creation tools and common Git branch-creation/push commands. It blocks a recognized create operation when the target policy rejects its name or cannot be loaded safely. Unrelated tools are left untouched.

## Post-create cleanup

The GitHub create-event workflow checks out the target repository's default branch and runs scripts/enforce_branch_name.py. The script uses scripts/branch_name_policy.py, accepts the repository default branch, ignores tag events, and deletes only a branch explicitly rejected by the loaded target validator. It verifies deletion with a read-back request.

If the custom validator or declared local policy cannot be loaded safely, the workflow fails visibly and does not delete the created ref. This is a last-resort detector for bypass paths; it is not immediate, atomic, or the primary enforcement mechanism.

## Important limitations

- These are agent-host controls, not GitHub server-side rules. They do not intercept every possible execution path or a user who deliberately disables/untrusts hooks.
- ChatGPT hosted conversations using connected GitHub tools do not automatically execute repository-local command hooks. Managed cloud MCP hooks require a supported managed Work/Codex configuration; personal hosted sessions do not gain local command execution merely because these files are present.
- Codex project hooks require the project layer to be trusted and the hook definition to be reviewed. Copilot hooks run only on supported CLI/cloud-agent surfaces and follow their repository trust settings.
- The hook validates branch-name syntax. The Skill and existing PR policy check remain responsible for ensuring the prefix matches the linked Issue title and that the Issue is real/open.
- If a host does not load a pre-tool hook, the agent must still follow the target repository's Skill and validator before using the GitHub connector. Do not report that a hook ran when it did not.

## Denial and recovery

A denial includes the invalid name and the source of the applicable policy. The agent must read the target repository's policy, choose a corrected name, and retry the same intended operation. It must not repeat the invalid call, bypass the hook through another transport, delete a branch as a substitute for correction, or create a recovery branch merely to evade a naming conflict.
