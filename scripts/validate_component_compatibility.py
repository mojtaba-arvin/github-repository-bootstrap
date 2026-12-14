#!/usr/bin/env python3
"""Validate the versioned component compatibility contract without third-party packages."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "component-compatibility.json"
SCHEMA_PATH = ROOT / "component-compatibility.schema.json"
MANIFEST_PATH = ROOT / "bootstrap-manifest.json"
COMPONENTS = ("github-repository-bootstrap", "github-agent-gateway")
SEMVER_RE = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-((?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
)
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
GATEWAY_DEV_LINE_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-dev\.(0|[1-9][0-9]*)$")
GATEWAY_RC_LINE_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-rc\.(0|[1-9][0-9]*)$")
GATEWAY_STABLE_LINE_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


def validate_schema(
    instance: Any, schema: dict[str, Any], path: str = "$",
    root_schema: dict[str, Any] | None = None,
) -> list[str]:
    """Small deterministic JSON Schema subset used by this self-contained policy repo."""
    root_schema = root_schema or schema
    if "$ref" in schema:
        reference = schema["$ref"]
        if not isinstance(reference, str) or not reference.startswith("#/"):
            return [f"{path}: external or malformed schema references are not supported"]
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
    matches = {
        "object": isinstance(instance, dict),
        "array": isinstance(instance, list),
        "string": isinstance(instance, str),
        "integer": type(instance) is int,
        "boolean": type(instance) is bool,
    }
    if expected in matches and not matches[expected]:
        return [f"{path}: expected {expected}"]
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
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate_schema(value, properties[key], f"{path}.{key}", root_schema))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {key}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{path}: array is shorter than minItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate_schema(item, item_schema, f"{path}[{index}]", root_schema))
    if isinstance(instance, int) and not isinstance(instance, bool):
        if instance < schema.get("minimum", instance):
            errors.append(f"{path}: integer is below minimum")
    return errors


def validate_commit_ref(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA_RE.fullmatch(value))


def gateway_version_compatible(actual: Any, baseline: Any) -> bool:
    """Accept Gateway versions that are not older than the declared dev/RC/stable baseline."""
    if not isinstance(actual, str) or not isinstance(baseline, str):
        return False
    if actual == baseline:
        return True

    baseline_dev = GATEWAY_DEV_LINE_RE.fullmatch(baseline)
    actual_dev = GATEWAY_DEV_LINE_RE.fullmatch(actual)
    baseline_rc = GATEWAY_RC_LINE_RE.fullmatch(baseline)
    actual_rc = GATEWAY_RC_LINE_RE.fullmatch(actual)
    actual_stable = GATEWAY_STABLE_LINE_RE.fullmatch(actual)

    if baseline_dev and actual_dev:
        return actual_dev.groups()[:3] == baseline_dev.groups()[:3] and int(actual_dev.group(4)) >= int(baseline_dev.group(4))
    if baseline_rc and actual_rc:
        return actual_rc.groups()[:3] == baseline_rc.groups()[:3] and int(actual_rc.group(4)) >= int(baseline_rc.group(4))
    if actual_stable:
        actual_core = tuple(int(part) for part in actual_stable.groups())
        baseline_core_match = baseline_dev or baseline_rc or GATEWAY_STABLE_LINE_RE.fullmatch(baseline)
        if baseline_core_match:
            baseline_core = tuple(int(part) for part in baseline_core_match.groups()[:3])
            return actual_core >= baseline_core
    return False


def component_version_compatible(name: str, actual: Any, baseline: Any) -> bool:
    if name == "github-agent-gateway":
        return gateway_version_compatible(actual, baseline)
    return actual == baseline


def is_compatible(combination: dict[str, Any], components: dict[str, Any]) -> bool:
    """Check contract compatibility while honoring explicit version-pair exclusions.

    The top-level components record the current baseline. Historical releases may
    remain supported when their exact pair is listed and the public contracts
    remain compatible; they must not be rejected merely for being below today's
    development baseline. An unsupported entry's required reason is an explicit
    policy exclusion even when its protocol/schema/task tuple is otherwise valid.
    """
    if "reason" in combination:
        return False
    versions = combination.get("components")
    if not isinstance(versions, dict):
        return False
    if any(not isinstance(versions.get(name), str) or not SEMVER_RE.fullmatch(versions[name]) for name in COMPONENTS):
        return False
    bootstrap_contracts = components["github-repository-bootstrap"].get("contracts", {})
    gateway_contracts = components["github-agent-gateway"].get("contracts", {})
    return (
        combination.get("manifest_schema") in bootstrap_contracts.get("manifest_schemas", [])
        and combination.get("gateway_protocol") == gateway_contracts.get("request_protocol")
        and combination.get("task_contract") == gateway_contracts.get("task_contract")
    )


def validate_matrix(matrix: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errors = validate_schema(matrix, schema)
    if errors:
        return errors
    components = matrix["components"]
    for name in COMPONENTS:
        item = components[name]
        if not SEMVER_RE.fullmatch(item["version"]):
            errors.append(f"components.{name}.version is not valid SemVer")
        if not validate_commit_ref(item["commit"]):
            errors.append(f"components.{name}.commit must be a full lowercase 40-character SHA")
        if item["channel"] == "development" and "-" not in item["version"]:
            errors.append(f"components.{name}: development channel requires a pre-release SemVer")
        if item["channel"] == "stable" and "-" in item["version"]:
            errors.append(f"components.{name}: stable channel cannot use a pre-release version")
    supported = matrix["supported_combinations"]
    unsupported = matrix["unsupported_combinations"]
    for collection_name, collection in (("supported_combinations", supported), ("unsupported_combinations", unsupported)):
        for index, combination in enumerate(collection):
            versions = combination.get("components", {})
            for name in COMPONENTS:
                version = versions.get(name) if isinstance(versions, dict) else None
                if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
                    errors.append(f"{collection_name}[{index}].components.{name} is not valid SemVer")
    if not any(is_compatible(item, components) for item in supported):
        errors.append("matrix must contain at least one supported combination")
    if any(not is_compatible(item, components) for item in supported):
        errors.append("supported_combinations contains an incompatible combination")
    if not any(not is_compatible(item, components) for item in unsupported):
        errors.append("matrix must contain at least one intentionally incompatible combination")
    if any(is_compatible(item, components) for item in unsupported):
        errors.append("unsupported_combinations contains a compatible combination")
    return errors


def validate_manifest_compatibility(manifest: dict[str, Any], matrix: dict[str, Any]) -> list[str]:
    """Ensure the checked-in manifest uses contracts declared by the matrix."""
    errors: list[str] = []
    schema_version = manifest.get("schema_version")
    bootstrap = matrix["components"]["github-repository-bootstrap"]
    if schema_version not in bootstrap.get("contracts", {}).get("manifest_schemas", []):
        errors.append(
            f"manifest schema_version {schema_version!r} is not declared by the Bootstrap compatibility contract"
        )
    desired = manifest.get("desired_state", {}).get("components", {})
    for name in COMPONENTS:
        declared = matrix["components"][name]
        actual = desired.get(name)
        if not isinstance(actual, dict):
            errors.append(f"manifest desired_state.components.{name} is missing")
            continue
        if not component_version_compatible(name, actual.get("version"), declared.get("version")):
            errors.append(f"manifest component {name} version is below or outside the compatibility policy")
        if name == "github-agent-gateway":
            if not validate_commit_ref(actual.get("commit")):
                errors.append("manifest component github-agent-gateway commit must be a full lowercase 40-character SHA")
        elif actual.get("commit") != declared.get("commit"):
            errors.append(f"manifest component {name} commit disagrees with compatibility matrix")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=MATRIX_PATH)
    parser.add_argument("--schema", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    args = parser.parse_args()
    try:
        matrix = json.loads(args.matrix.read_text(encoding="utf-8"))
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"COMPATIBILITY_INVALID: {type(exc).__name__}", file=sys.stderr)
        return 2
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        print("COMPATIBILITY_INVALID: unsupported or missing JSON Schema draft", file=sys.stderr)
        return 2
    errors = validate_matrix(matrix, schema)
    errors.extend(validate_manifest_compatibility(manifest, matrix))
    if errors:
        for error in errors:
            print(f"COMPATIBILITY_INVALID: {error}", file=sys.stderr)
        return 1
    print("COMPATIBILITY_VALID: supported and incompatible combinations verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
