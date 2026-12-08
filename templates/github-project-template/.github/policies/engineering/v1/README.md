# Engineering Baseline v1

This target repository carries a self-contained copy of the public engineering policy package.

- `engineering-policy.json`: canonical baseline configuration.
- `engineering-policy.schema.json`: configuration schema.
- `STANDARD.md`: human-readable engineering requirements.

The target-local configuration is `.github/engineering-policy.json`. It starts with the v1 defaults and may be adapted by repository owners. Keep `dataset_readiness.merge_gate` false.

This package does not replace stronger target-local architecture, security, CI, branch, review, or release requirements. File presence alone is not proof that a validator or workflow enforces a rule.
