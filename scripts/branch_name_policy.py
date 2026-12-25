#!/usr/bin/env python3
"""Resolve the branch-name policy for Bootstrap and consuming repositories."""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class BranchPolicyError(RuntimeError):
    """Raised when the repository's declared branch policy cannot be loaded safely."""


@dataclass(frozen=True)
class BranchNamePolicy:
    source: str
    validator: Callable[[str], object]

    def accepts(self, name: str) -> bool:
        if not isinstance(name, str) or not name:
            return False
        try:
            result = self.validator(name)
        except Exception as exc:
            raise BranchPolicyError(
                f"{self.source} raised {type(exc).__name__}"
            ) from exc
        if type(result) is not bool:
            raise BranchPolicyError(f"{self.source} must return a bool")
        return result


def _load_module(path: Path, module_name: str, root: Path):
    if path.is_symlink() or not path.is_file():
        raise BranchPolicyError(f"validator path is not a regular file: {path}")
    for directory in (root, root / "scripts"):
        value = str(directory)
        if value not in sys.path:
            sys.path.insert(0, value)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise BranchPolicyError(f"could not create an import loader for {path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise BranchPolicyError(
            f"could not import branch validator {path.relative_to(root)}"
        ) from exc
    return module


def load_branch_name_policy(repository_root: str | Path | None = None) -> BranchNamePolicy:
    """Load a consumer validator when present, otherwise the Bootstrap default.

    A consumer-specific policy document without its executable validator is an
    error. Falling back to Bootstrap's no-slug rule in that case could delete a
    branch that is valid under the consumer's declared policy.
    """
    root = Path(repository_root or Path(__file__).resolve().parents[1]).resolve()
    if not root.is_dir():
        raise BranchPolicyError(f"repository root is not a directory: {root}")

    consumer_validator = root / "scripts" / "validate_branch_name.py"
    if consumer_validator.exists() or consumer_validator.is_symlink():
        module = _load_module(
            consumer_validator,
            "bootstrap_consumer_branch_validator",
            root,
        )
        validator = getattr(module, "is_valid_branch_name", None)
        if not callable(validator):
            raise BranchPolicyError(
                "scripts/validate_branch_name.py must export "
                "is_valid_branch_name(name: str) -> bool"
            )
        return BranchNamePolicy(
            "consumer validator scripts/validate_branch_name.py",
            validator,
        )

    local_policy_documents = (
        root / "docs" / "governance" / "branch-naming.md",
        root / "docs" / "governance" / "branch-naming-policy.md",
    )
    declared_local_policy = [
        path for path in local_policy_documents
        if path.exists() or path.is_symlink()
    ]
    if declared_local_policy:
        names = ", ".join(str(path.relative_to(root)) for path in declared_local_policy)
        raise BranchPolicyError(
            f"consumer branch policy document(s) exist ({names}) but "
            "scripts/validate_branch_name.py is missing; refusing Bootstrap fallback"
        )

    bootstrap_validator = root / "scripts" / "check_branch_name.py"
    module = _load_module(
        bootstrap_validator,
        "bootstrap_default_branch_validator",
        root,
    )
    validator = getattr(module, "valid_name", None)
    if not callable(validator):
        raise BranchPolicyError(
            "scripts/check_branch_name.py must export valid_name(name: str) -> bool"
        )
    return BranchNamePolicy(
        "Bootstrap default scripts/check_branch_name.py",
        validator,
    )
