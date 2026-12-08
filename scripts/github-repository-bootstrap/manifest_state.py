#!/usr/bin/env python3
"""Validate, migrate, audit, and plan changes for a Bootstrap manifest.

All commands are read-only by default. Only migrate --write replaces a
manifest, using an atomic same-directory write after both schemas validate.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "bootstrap-manifest.json"
DEFAULT_SCHEMA = ROOT / "bootstrap-manifest.schema.json"
LEGACY_SCHEMA = ROOT / "bootstrap-manifest-v1.schema.json"
DEFAULT_MATRIX = ROOT / "component-compatibility.json"
OBSERVED_SCHEMA = ROOT / "bootstrap-observed-state.schema.json"
CURRENT_SCHEMA_VERSION = 2
PUBLIC_COMPONENTS = ("github-repository-bootstrap", "github-agent-gateway")


def validate_schema(
    instance: Any,
    schema: dict[str, Any],
    path: str = "$",
    root_schema: dict[str, Any] | None = None,
) -> list[str]:
    """Validate the deterministic JSON-Schema subset used by these contracts."""
    root_schema = root_schema or schema
    if "$ref" in schema:
        reference = schema["$ref"]
        if not isinstance(reference, str) or not reference.startswith("#/"):
            return [f"{path}: external or malformed schema references are unsupported"]
        target: Any = root_schema
        for part in reference[2:].split("/"):
            target = target.get(part) if isinstance(target, dict) else None
        if not isinstance(target, dict):
            return [f"{path}: unresolved schema reference {reference}"]
        return validate_schema(instance, target, path, root_schema)

    errors: list[str] = []
    for subschema in schema.get("allOf", []):
        errors.extend(validate_schema(instance, subschema, path, root_schema))

    expected = schema.get("type")
    if expected is not None:
        accepted = expected if isinstance(expected, list) else [expected]
        checks = {
            "object": isinstance(instance, dict),
            "array": isinstance(instance, list),
            "string": isinstance(instance, str),
            "integer": type(instance) is int,
            "boolean": type(instance) is bool,
            "null": instance is None,
        }
        if not any(checks.get(kind, False) for kind in accepted):
            return [f"{path}: expected {' or '.join(accepted)}"]

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value is not in the allowed enum")

    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            errors.append(f"{path}: string is shorter than minLength")
        pattern = schema.get("pattern")
        if pattern and not re.fullmatch(pattern, instance):
            errors.append(f"{path}: string does not match pattern")

    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required property {key}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate_schema(value, properties[key], f"{path}.{key}", root_schema))
            elif additional is False:
                errors.append(f"{path}: unexpected property {key}")
            elif isinstance(additional, dict):
                errors.extend(validate_schema(value, additional, f"{path}.{key}", root_schema))

    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{path}: array is shorter than minItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate_schema(item, item_schema, f"{path}[{index}]", root_schema))

    if type(instance) is int and instance < schema.get("minimum", instance):
        errors.append(f"{path}: integer is below minimum")
    return errors


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON from {path}: {type(exc).__name__}") from exc


def validate_with_schema(document: Any, schema_path: Path) -> list[str]:
    schema = load_json(schema_path)
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        return ["$: unsupported or missing JSON Schema draft"]
    return validate_schema(document, schema)


def validate_v2(document: Any, schema_path: Path = DEFAULT_SCHEMA) -> None:
    errors = validate_with_schema(document, schema_path)
    if errors:
        raise ValueError("manifest is invalid: " + "; ".join(errors))


def migrate_v1_to_v2(document: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    """Move v1 ownership data into explicit desired/observed/applied state."""
    components = matrix.get("components")
    if not isinstance(components, dict) or any(name not in components for name in PUBLIC_COMPONENTS):
        raise ValueError("compatibility matrix is missing a required public component")

    desired_components: dict[str, Any] = {}
    for name in PUBLIC_COMPONENTS:
        component = components[name]
        for field in ("repository", "version", "channel", "commit", "contracts"):
            if field not in component:
                raise ValueError(f"compatibility matrix component {name} is missing {field}")
        desired_components[name] = copy.deepcopy(component)

    migrated = copy.deepcopy(document)
    managed_paths = migrated.pop("managed_paths")
    migrated["schema_version"] = 2
    migrated["desired_state"] = {
        "profile": migrated["profile"],
        "components": desired_components,
        "managed_paths": managed_paths,
    }
    migrated["observed_state"] = {
        "status": "NOT_OBSERVED",
        "observed_at": None,
        "repository": {},
        "managed_paths": {},
    }
    migrated["applied_state"] = {
        "status": "NOT_RECORDED",
        "operations": [],
    }
    migrated["migration_state"] = {
        "history": [{
            "id": "manifest-v1-to-v2",
            "from_version": 1,
            "to_version": 2,
            "status": "completed",
        }]
    }
    return migrated


Migration = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
MIGRATIONS: dict[int, tuple[int, str, Migration]] = {
    1: (2, "manifest-v1-to-v2", migrate_v1_to_v2),
}


def migrate_document(
    document: dict[str, Any],
    matrix: dict[str, Any],
    legacy_schema_path: Path = LEGACY_SCHEMA,
    current_schema_path: Path = DEFAULT_SCHEMA,
) -> dict[str, Any]:
    """Run ordered migrations; rerunning a completed migration is a no-op."""
    current = document.get("schema_version")
    if type(current) is not int:
        raise ValueError("manifest schema_version must be an integer")
    if current > CURRENT_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported future manifest schema_version {current}; refusing to downgrade"
        )
    if current == CURRENT_SCHEMA_VERSION:
        validate_v2(document, current_schema_path)
        return copy.deepcopy(document)

    errors = validate_with_schema(document, legacy_schema_path)
    if errors:
        raise ValueError("legacy manifest is invalid: " + "; ".join(errors))

    migrated = copy.deepcopy(document)
    while current < CURRENT_SCHEMA_VERSION:
        migration = MIGRATIONS.get(current)
        if migration is None:
            raise ValueError(f"no registered migration from schema_version {current}")
        target, _migration_id, apply = migration
        if target <= current:
            raise ValueError(f"invalid migration registry entry at schema_version {current}")
        migrated = apply(migrated, matrix)
        current = migrated.get("schema_version")
        if current != target:
            raise ValueError("migration did not advance to its declared target schema")
    validate_v2(migrated, current_schema_path)
    return migrated


def validate_observed_snapshot(observed: dict[str, Any], expected_repository: str) -> None:
    errors = validate_with_schema(observed, OBSERVED_SCHEMA)
    if errors:
        raise ValueError("observed snapshot is invalid: " + "; ".join(errors))
    if observed["repository"] != expected_repository:
        raise ValueError("observed snapshot repository does not match the manifest repository")


def audit_document(manifest: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic read-only desired-vs-observed diff."""
    validate_v2(manifest)
    validate_observed_snapshot(observed, manifest["repository"])
    observed_paths = observed["managed_paths"]

    diff: list[dict[str, Any]] = []
    desired_paths = manifest["desired_state"]["managed_paths"]
    for path, desired in sorted(desired_paths.items()):
        owner = desired["owner"]
        current = observed_paths.get(path)
        if owner != "bootstrap-managed":
            status = "UNMANAGED"
        elif current is None or current.get("exists") is False:
            status = "MISSING"
        elif current.get("readable") is False:
            status = "UNREADABLE"
        elif current.get("sha256") == desired.get("sha256"):
            status = "MATCH"
        else:
            status = "DRIFT"
        diff.append({
            "path": path,
            "owner": owner,
            "status": status,
            "desired_sha256": desired.get("sha256"),
            "observed_sha256": None if current is None else current.get("sha256"),
        })

    extra_paths = sorted(set(observed_paths) - set(desired_paths))
    for path in extra_paths:
        diff.append({
            "path": path,
            "owner": "untracked",
            "status": "UNTRACKED",
            "desired_sha256": None,
            "observed_sha256": observed_paths[path].get("sha256"),
        })

    counts: dict[str, int] = {}
    for item in diff:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "repository": manifest["repository"],
        "default_branch": observed["default_branch"],
        "schema_version": manifest["schema_version"],
        "diff": diff,
        "summary": dict(sorted(counts.items())),
    }


def plan_document(manifest: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
    """Propose only safe creates; never overwrite drifted or unmanaged files."""
    audit = audit_document(manifest, observed)
    operations: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for item in audit["diff"]:
        if item["owner"] != "bootstrap-managed":
            continue
        if item["status"] == "MISSING":
            operations.append({
                "path": item["path"],
                "action": "create",
                "status": "proposed",
                "expected_sha256": item["desired_sha256"],
            })
        elif item["status"] in ("DRIFT", "UNREADABLE"):
            conflicts.append({
                "path": item["path"],
                "reason": "MANAGED_PATH_DRIFT" if item["status"] == "DRIFT" else "MANAGED_PATH_UNREADABLE",
            })

    payload = {
        "repository": audit["repository"],
        "status": "BLOCKED" if conflicts else "READY",
        "operations": operations,
        "conflicts": conflicts,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["plan_id"] = hashlib.sha256(canonical).hexdigest()
    return payload


def write_json_atomic(path: Path, document: dict[str, Any]) -> None:
    """Replace one manifest atomically after validation; preserve file permissions."""
    content = json.dumps(document, indent=2, sort_keys=True) + "\n"
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def emit(document: dict[str, Any]) -> None:
    print(json.dumps(document, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "migrate", "audit", "plan"))
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--observed", type=Path)
    parser.add_argument("--write", action="store_true", help="atomically replace the manifest after migration")
    args = parser.parse_args(argv)

    try:
        document = load_json(args.manifest)
        if args.command == "validate":
            validate_v2(document)
            print("MANIFEST_VALID: schema_version 2")
            return 0
        if args.command == "migrate":
            matrix = load_json(args.matrix)
            migrated = migrate_document(document, matrix)
            if args.write:
                write_json_atomic(args.manifest, migrated)
                print("MANIFEST_MIGRATED: schema_version 2 written atomically")
            else:
                emit(migrated)
            return 0
        if args.write:
            raise ValueError("--write is valid only with the migrate command")
        if args.observed is None:
            raise ValueError(f"{args.command} requires --observed <snapshot.json>")
        observed = load_json(args.observed)
        emit(audit_document(document, observed) if args.command == "audit"
             else plan_document(document, observed))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"MANIFEST_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
