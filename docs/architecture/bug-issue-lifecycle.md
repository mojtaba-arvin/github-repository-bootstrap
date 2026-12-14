# Bug Issue Lifecycle

## Purpose

A `bug` label classifies a reported defect. It is not proof of implementation, priority, ownership, or completion. This procedure applies to every Bug Issue within the repository's active product scope and supplements the canonical [Issue Lifecycle Policy](../../policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md).

## 1. Triage

For each open Bug, inspect the current default branch, relevant versions, implementation, tests, related Issues, PRs, and workflow evidence. Record:

- affected version, ref, or environment;
- expected versus actual behavior and user impact;
- minimal reproduction, or a bounded investigation plan;
- evidence gathered and what remains unknown;
- target-local severity/priority and the next responsible actor.

Do not infer severity or priority from the label alone. If the defect cannot yet be reproduced, retain an investigation with a concrete next step rather than silently closing it.

## 2. Disposition

Choose and record one explicit disposition:

| Disposition | Meaning | State |
|---|---|---|
| `CONFIRMED_ACTIONABLE` | Reproduced or sufficiently evidenced in-scope defect | Open |
| `INVESTIGATE` | Agent-solvable uncertainty with a bounded next step | Open |
| `DUPLICATE` | Same defect is owned by a canonical Issue | Close only after linking canonical Issue |
| `NOT_REPRODUCIBLE_PENDING_EVIDENCE` | Current evidence is insufficient | Open |
| `OUT_OF_SCOPE` | Defect is outside current authorized product scope | Close as not planned with rationale |
| `UNKNOWN_PRESERVE` | Evidence or ownership is ambiguous | Open |

A duplicate must link its canonical Issue. An out-of-scope, withdrawn, or deferred disposition must state why no current-scope work remains. Unknown evidence is never a closure reason.

## 3. Assign executable work

A confirmed in-scope defect must have:

- one concrete next action;
- a responsible actor (assignee where supported by repository practice);
- priority under the target's own severity model;
- measurable acceptance criteria and verification steps;
- a linked implementation PR when code changes are required.

Do not leave an agent-solvable Bug in an unowned Backlog state without a documented reason and next action. A blocker must identify the exact dependency, why it prevents the next step, its responsible actor, current evidence, and the next review/action. Labels such as `blocked` or `needs-human` are not evidence by themselves. Continue independent work while a separate item awaits an owner or third party.

## 4. Verify before completion

Close as completed only when all applicable conditions hold:

1. The correction is merged to the intended target branch, or an equivalent independently verified correction is present.
2. The exact merged PR/head or correction commit is identified.
3. The fix addresses the reported defect, not merely a related symptom or adjacent task.
4. The Bug's acceptance criteria pass against the merged correction; the relevant test/run is current for that exact head.
5. Remaining limitations and untested environments are stated accurately.
6. A durable Issue-thread comment links the correction and verification evidence.

A merged PR alone does not prove a Bug is fixed. If a PR is closed without merge, keep the Bug open unless it is independently fixed or an explicit not-planned disposition applies. Reopen or retain the Bug if verification fails or the defect regresses.

## 5. Separate execution records from engineering Bugs

A Gateway request, workflow tracker, CI run, or other automation record has its own lifecycle. A failed, cancelled, or successful operation does not implicitly close an ordinary engineering Bug. Likewise, closing a Gateway request tracker records the execution/observation outcome only; remediation remains in the owning engineering Issue.

## 6. Reconcile the backlog

On each relevant implementation merge and during periodic backlog review:

- inventory all open Issues carrying the target repository's Bug label;
- identify confirmed defects with no owner, priority, next action, or linked PR;
- identify stale blockers and false dependencies;
- find merged fixes whose Bug Issues remain open and verify acceptance before closing;
- find closed Bugs whose linked fixes never merged or whose evidence is missing;
- find duplicate/superseded Bugs and link the canonical record before closure;
- preserve unknown and mandatory acceptance gates as open;
- report counts by disposition, with direct Issue links and evidence gaps.

Age is an alert for triage, never a reason to close. Never bulk-close Bugs based only on labels, PR state, branch age, or Issue age. A successful workflow, closed Gateway request, or terminal API response is not a fix.

## Closure guardrails

- Use `completed` only for verified correction and satisfied acceptance criteria.
- Use `not_planned` only for an explicitly justified duplicate, out-of-scope, withdrawn, or deferred decision; explain that this is a planning disposition, not a successful fix.
- Do not close mandatory security, correctness, compliance, or user-requested acceptance gates merely because the agent cannot perform an external action.
- Preserve Issue history and add a durable explanation for every disposition.
