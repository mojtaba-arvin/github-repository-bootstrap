# CI optimization learning log

This is an evidence ledger, not a generic best-practice list. Add a new dated entry after each repository optimization with verified run/commit evidence. Keep project-specific details in case studies; promote only validated, portable conclusions into the parent Skill or scenario matrix.

## Evidence classification

- **Invariant:** required for safe CI routing across repositories.
- **Strong default:** broadly useful; validate against target architecture.
- **Context-dependent:** useful only under recorded conditions.
- **Hypothesis:** not yet sufficiently validated; do not encode as a rule.

Each entry must record: date, repository visibility, issue/PR, exact commit SHA, workflow run IDs and URLs, baseline and optimized scenario, changed behavior, measured metrics, validation coverage, limitations, confidence, and any superseded entry.

## 2026-12-11 — GHIF: path-selective PR validation

- **Repository:** [mojtaba-arvin/ghif](https://github.com/mojtaba-arvin/ghif) (public).
- **Tracking:** [Issue #177](https://github.com/mojtaba-arvin/ghif/issues/177), [PR #178](https://github.com/mojtaba-arvin/ghif/pull/178).
- **Merged commit:** `abfd98afe47ce33c10a5a945e0d01e947440484f`.
- **Observed baseline:** A documentation-only change had started Go tests (~2m21s), Compose E2E (~2m05s), and container validation (~3m18s). The same commit was also validated through both branch-push and PR event paths, duplicating work.
- **Implemented:** Path classification into docs, Go, Compose, container, and full-validation dimensions; a single PR-centered validation path for feature branches; conservative full validation for unknown paths and CI routing/workflow changes; explicit aggregate-gate evaluation; classifier/gate tests; documented scenario policy.
- **Verified evidence:** [Initial full PR validation run](https://github.com/mojtaba-arvin/ghif/actions/runs/48766510067) completed successfully on the PR candidate. [Post-merge image publication run](https://github.com/mojtaba-arvin/ghif/actions/runs/48767078728) was a separate publication flow, not PR validation. The latter was still in progress at the last observation; do not claim its terminal outcome.
- **Regression discovered during implementation:** Full-validation and unknown-path branches initially risked suppressing the docs check for mixed changes. The classifier was corrected to preserve the union of selected checks, with explicit mixed-change regression tests.
- **Portable lessons:**
  - **Invariant:** Unknown paths and failed diff retrieval must never become a low-cost skip; fail closed.
  - **Invariant:** A required aggregate gate must explicitly reject failed/cancelled/unexpectedly skipped or missing dependencies.
  - **Invariant:** Mixed changes require the union of checks; setting a full-validation flag must not erase independent validations such as docs.
  - **Strong default:** Avoid duplicate push + PR validation of the same feature-branch SHA when one authoritative PR workflow is sufficient.
  - **Strong default:** Keep a stable required aggregate check while routing expensive jobs selectively.
  - **Context-dependent:** A documentation-only PR may skip Go, integration, Compose, and image builds only after confirming docs do not affect generated artifacts, executable examples, build inputs, or release metadata.
  - **Context-dependent:** Container publication remains a separate post-merge concern; do not conflate it with PR validation or accidentally suppress a legitimate release/publish trigger.
- **Performance outcome:** The optimized PR full-validation run succeeded, but an equivalent optimized docs-only run and a multi-sample before/after comparison were not captured in the evidence available for this entry. **Latency improvement is therefore not yet quantitatively verified.**
- **Confidence:** High for the observed baseline duplication and classifier/gate regression; medium for generalized routing lessons; performance gain unmeasured.
- **Follow-up:** On the next docs-only PR, record selected jobs, queue time, critical-path duration, and runner-minutes; compare against the baseline under similar runner/cache conditions.
