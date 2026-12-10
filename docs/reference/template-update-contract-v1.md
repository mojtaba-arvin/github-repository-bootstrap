# Template Update Preview/Apply Contract v1

The Bootstrap template updater exposes a credential-agnostic Python API for existing schema-v2 adopters. The caller owns GitHub App authentication and injects an object implementing `graphql(query, variables)` and `rest(method, endpoint, payload)`; Bootstrap never mints, stores, or discovers credentials.

## API

Import `preview_template_update`, `apply_template_update`, and `idempotency_key_for_preview` from `template_update_contract`.

- `preview_template_update(..., github_api_client=client)` runs the existing composite planner with `preview_only=True`. It must return `no_writes=true` and `writes_performed=false`. A READY result binds the exact immutable source commit, destination default-branch SHA, plan digest, changed paths, and audit plan.
- `apply_template_update(preview, idempotency_key=..., github_api_client=client)` accepts only a READY Preview, checks that the top-level digest equals the embedded plan ID, verifies the payload-bound idempotency key, then reruns the same planner and passes the exact digest and destination base SHA to the existing PR-only Apply engine.
- The Apply engine rechecks the current destination base and recomputes the plan before creating any Git objects or refs. It creates/reuses an issue-linked branch and PR; it never writes the default branch or auto-merges.
- A repeated identical Apply reuses the same source-correlated Issue/branch/PR. The idempotency key is SHA-256 over target repository, source repository, source commit, destination base SHA, and Preview digest. Any changed payload produces a different key and the prior key is rejected.
- The verified Gateway BOOTSTRAP_CHILD result is a required Preview and Apply input for this v1 composite contract. It is included in the canonical plan digest; Apply must receive the same verified child result or the recomputed digest will not match. Gateway may also inject an explicit trusted commit identity resolved from its actor allowlist; Bootstrap validates and forwards it without reading local Git identity or environment variables.

## Ownership and failure behavior

Only `bootstrap-managed` paths are eligible for update. `repository-owned`, `owner-managed`, and `externally-managed` paths remain untouched. Untracked destination collisions, retired source ownership, unsafe paths, unapproved local drift, invalid source digests, stale destination bases, and Preview digest mismatches fail closed.

## Minimal integration

```python
from pathlib import Path
from template_update_contract import preview_template_update, apply_template_update

preview = preview_template_update(
    target_repository="owner/consumer",
    source_commit="<40-character-source-sha>",
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
)
if preview["status"] != "READY":
    raise RuntimeError(f"Preview blocked: {preview['status']}")

result = apply_template_update(
    preview,
    idempotency_key=preview["idempotency_key"],
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
)
```

The stable JSON envelope is defined in [template-update-contract-v1.schema.json](../../schemas/template-update-contract-v1.schema.json). Contract tests run with `python -m unittest discover -s tests -p 'test_template_update_contract.py'`.
