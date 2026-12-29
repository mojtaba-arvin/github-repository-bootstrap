# Destination branch-policy attestation v1

## Purpose

A consumer with a coherent custom branch policy can let Bootstrap plan a Template Update without executing destination code or assuming the shared default policy. The consumer owns a branch-policy.json file at the repository root or .github/branch-policy.json. Exactly one of these paths may exist.

The attestation is a versioned statement of the effective branch policy. It binds the selected validator and every present branch-policy support, enforcement, hook, and documentation file by SHA-256. It is destination-owned and is never replaced by a generic Template Update.

## Contract

The file must conform to schemas/branch-policy-attestation-v1.schema.json and contain exactly these fields:

- schema_version: integer 1.
- branch_pattern: one full-string regular expression representing every accepted branch form. Multiple accepted patterns must be combined into this single expression.
- preferred_branch_template: deterministic branch template containing exactly one {issue_number} placeholder. The rendered candidate must match branch_pattern; the planner does not try a different slug or fallback.
- validator: exact selected validator path and SHA-256. Supported paths are scripts/validate-branch-name.mjs, scripts/validate_branch_name.py, scripts/policy.py, and scripts/check_branch_name.py.
- bound_files: exact mapping from every other present branch-policy support, enforcement, hook, and documentation path to its SHA-256. This includes any present loader, dependency module that defines allowed branch types, secondary validator, host adapter, post-create enforcement script, workflow, hook, Skill, and governance document. It excludes the attestation file itself.

No unbound branch-policy path may be present. The bound_files keys must equal the complete set of present branch-policy paths other than the attestation file; extra entries and missing entries both fail closed. The selected validator must appear in bound_files, and its digest must equal validator.sha256.

## Example

The digest strings below are illustrative placeholders. A real attestation must use SHA-256 values computed from the exact current file bytes.

    {
      "schema_version": 1,
      "branch_pattern": "^(main|(?:feat|fix|docs)/issue-[1-9][0-9]*)$",
      "preferred_branch_template": "feat/issue-{issue_number}",
      "validator": {
        "path": "scripts/validate_branch_name.py",
        "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "bound_files": {
        "scripts/validate_branch_name.py": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "scripts/branch_name_policy.py": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        ".github/workflows/branch-name-enforcement.yml": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
        ".github/hooks/branch-name-enforcement.json": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
        ".agents/skills/branch-naming/SKILL.md": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
        "docs/branch-naming-policy.md": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
      }
    }

## Planning and integrity rules

1. The planner reads the attestation and all bound files from the same immutable destination default-branch tree.
2. It validates the strict v1 shape, compiles branch_pattern, checks the preferred template with representative positive Issue numbers, and verifies every SHA-256 binding.
3. Before any branch or PR write, the planner renders the preferred template with the actual tracking Issue number, validates that exact candidate against branch_pattern with a full-string match, and rejects Git-invalid ref components such as empty, dot-prefixed, dot-suffixed, or .lock path segments.
4. The attestation and verified hashes are included in the Preview plan, so Apply is bound to the exact same policy bytes.
5. The planner never executes destination Python, JavaScript, shell, workflow, or hook code. The attestation is an explicit owner-authored statement; its hashes make the statement stale if any bound file changes.
6. If a support file changes, a new unbound path appears, a digest is stale, the schema has unknown fields, or the preferred template does not match the declared pattern, Preview fails closed before creating a destination ref or PR.
7. The attestation file must not be listed as Bootstrap-managed in the source manifest. In the destination manifest it may be omitted (untracked destination-owned) or explicitly listed as repository-owned; any other owner classification is rejected.
8. Generic Template Updates never overwrite the attestation file. If an update changes any bound support file, the existing attestation becomes stale and the destination owner must refresh it through a separately reviewed change before the next Template Update.

## Legacy literal validators

Without a v1 attestation, the planner retains the existing fail-closed behavior. It may parse exactly one literal BRANCH_NAME_PATTERN regex from scripts/validate-branch-name.mjs, or one literal PATTERN or BRANCH_PATTERN assignment from a supported Python validator, either as a string literal or a one-argument re.compile(...) call. Dynamic expressions, multiple competing constants, unbound custom support files, and modified Bootstrap enforcement files remain unsupported. A custom validator with multiple accepted patterns should use this attestation contract rather than relying on inference.
