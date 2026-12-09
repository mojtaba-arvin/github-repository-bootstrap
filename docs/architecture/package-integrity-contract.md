# Package integrity contract

**Status:** Proposed contract, v1 schema introduced by PR 1  
**Tracking:** [Issue #197](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/197)

## Problem

A Bootstrap component can be selected for distribution while one or more files it needs are omitted from the final adoption bundle. A Markdown link can resolve in the source checkout and still be broken after installation because the linked file was not selected. A conflict-free file-copy plan is therefore not sufficient evidence that the distributed package is usable.

The package contract is independent of the manifest's ownership model. In particular, `repository-owned` describes who maintains a path; it does not prove that the path is irrelevant to a selected package, nor does package membership transfer ownership to Bootstrap.

## Three independent decisions

| Concern | Question | Authority |
|---|---|---|
| Component selection | Which capabilities are selected for distribution? | Profile/component selection |
| Package membership and dependency resolution | Which files and packages must accompany a selected capability? | Versioned package-integrity contract |
| Ownership | Who may maintain and update each destination path? | Destination manifest ownership |

The resolver computes a package's transitive dependency closure. Ownership is evaluated separately for every resolved path. A required dependency that is not present in the final installable filesystem blocks the plan, regardless of whether that path exists elsewhere in the source repository.

## Contract file and schema

The v1 JSON Schema is `schemas/package-integrity-v1.schema.json`. A contract document has this shape:

```json
{
  "contract_version": 1,
  "packages": [
    {
      "id": "public-agent-skills",
      "version": 1,
      "members": [
        {"path": ".agents/skills/README.md"},
        {"path": ".agents/skills/example/SKILL.md"}
      ],
      "dependencies": [
        {
          "kind": "path",
          "path": "docs/architecture/agent-skill-host-compatibility.md",
          "requirement": "required"
        }
      ]
    }
  ]
}
```

A package member is a direct member of that package. A dependency may reference another package by stable package ID or a repository-relative path. Dependencies are explicitly classified as `required` or `optional`; no dependency is inferred from ownership. Required dependencies participate in closure and must resolve into the final install set. Optional dependencies may be absent, but if present they are still subject to path, link, and ownership checks.

Package IDs are stable identifiers, not filesystem paths. Package versions are positive integers and change when the package's membership or dependency semantics change incompatibly. Contract version governs the schema; package version governs one package's contents.

## Path and ownership rules

- Paths are repository-relative, canonical POSIX paths.
- Absolute paths, empty paths, traversal segments, backslashes, NUL bytes, and ambiguous repeated separators are invalid.
- Package membership does not create, replace, or delete files.
- Package membership does not change `owner` in `desired_state.managed_paths`.
- Every resolved path is checked against the destination ownership manifest independently.
- Only `bootstrap-managed` paths are eligible for Bootstrap writes under the existing adoption transaction.
- A required package dependency may be repository-owned or owner-managed. In that case the resolver must prove that the destination already supplies a compatible file; it must not silently copy or take ownership of it.
- A required dependency that is not in the final install set is a package-integrity failure even if it exists in the source checkout.

## Deterministic resolution and diagnostics

Resolution is deterministic: package IDs, member paths, dependencies, and diagnostics are normalized and sorted before serialization. Duplicate package IDs, duplicate member paths with conflicting declarations, unknown package references, dependency cycles, unsafe paths, and unresolved required dependencies are errors.

Diagnostics must identify the package, declaring path/package, dependency target, requirement, and stable error code. Optional missing dependencies are reported as non-blocking diagnostics. Required dependency failures are blocking.

## Validation boundary and rollout

This PR introduces the contract and schema only. It intentionally does not alter current Preview, Apply, source CI, or ownership behavior.

The follow-up validator PR will validate links and anchors against the materialized final package filesystem, not the source repository. The transaction-enforcement PR will rerun validation for the exact pinned source commit and destination base SHA before any write, and bind the result to the canonical plan digest.

## Compatibility

Existing schema-v2 manifests remain valid and retain their current ownership semantics. The package contract is an additional distribution description, not a manifest schema migration. Consumers that do not yet understand package contracts continue to use the current behavior until enforcement is introduced in a later reviewed PR. Unknown contract versions must fail closed when a validator claims to process them.

## Acceptance

- Package membership and dependencies are represented independently from ownership.
- Required and optional dependencies are explicit.
- The schema rejects malformed contract structure and unsafe path forms.
- The contract has no side effects and does not change existing adoption behavior.
- Later enforcement evaluates the final installed filesystem for every supported profile and distributable Skill.


## Enforced Preview and Apply behavior

The source validator is `scripts/github-repository-bootstrap/validate_package_integrity.py`; the production package declaration is `package-integrity.json`. Source CI validates the complete distributable package without network access.

Adoption Preview loads the package contract from the exact pinned source checkout, resolves its dependency closure, and reads only those dependency paths plus the existing bounded managed-path snapshot from the destination base SHA. It evaluates a virtual final filesystem composed of:

- Package members and Bootstrap-managed dependency paths that the plan will install.
- Explicit dependencies already present as regular readable files in the destination snapshot.
- No source-only dependency that is absent from the actual install operation set.

A destination dependency that is a symlink, gitlink, directory, unreadable blob, or otherwise not a regular file is rejected. A required dependency missing from both the install set and destination snapshot blocks Preview. Markdown link and anchor diagnostics are included in the plan and therefore affect the canonical `plan_id`.

Apply repeats the package validation after re-reading the exact destination base SHA and rebuilding the adoption plan. It does not rely only on the earlier Preview's validation result. If the second package validation is blocked, or if the resulting plan digest differs, Apply returns without creating an issue, branch, commit, or pull request.

The Preview report includes package-integrity status and diagnostics. The validator implementation, production package contract, and schema are included in the tool identity digest, so changing validation logic or the dependency declaration changes the plan identity.

## Ownership and distribution example

The package contract declares that a file is required for a distributable Skill. The destination manifest independently declares whether Bootstrap may install and update that file. For a required path dependency:

- If its owner is `bootstrap-managed`, the adoption plan may install it and the validator checks the planned install bytes.
- If its owner is repository-owned or otherwise not Bootstrap-managed, the destination must already contain a compatible regular file.
- Package membership never changes ownership and never authorizes overwriting a destination-owned file.
