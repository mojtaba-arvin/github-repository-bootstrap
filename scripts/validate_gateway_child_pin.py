#!/usr/bin/env python3
"""Fail closed when the pinned Gateway Child Skill lock disagrees with Gateway VERSION."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

MIN_GATEWAY_CHILD_VERSION = "0.3.3"


def read_gateway_version(repository: str, ref: str) -> str:
    url = f"https://raw.githubusercontent.com/{repository}/{ref}/VERSION"
    request = Request(url, headers={"Accept": "text/plain", "User-Agent": "github-repository-bootstrap-release-validator"})
    with urlopen(request, timeout=15) as response:
        version = response.read().decode("utf-8").strip()
    if not version:
        raise ValueError("pinned Gateway VERSION is empty")
    return version


def version_tuple(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)", value)
    if not match:
        raise ValueError(f"Gateway VERSION is not stable semantic versioning: {value!r}")
    return tuple(int(part) for part in match.groups())


def validate_gateway_child_pin(root: Path, version_reader=read_gateway_version) -> str:
    config = json.loads((root / ".github/agent-gateway.json").read_text(encoding="utf-8"))
    lock = json.loads((root / ".github/agent-gateway-skill.json").read_text(encoding="utf-8"))
    manifest = json.loads((root / "bootstrap-manifest.json").read_text(encoding="utf-8"))
    source = lock.get("source") if isinstance(lock, dict) else None
    repository = config.get("gateway_repository") if isinstance(config, dict) else None
    ref = config.get("gateway_ref") if isinstance(config, dict) else None
    if not isinstance(repository, str) or not isinstance(ref, str) or len(ref) != 40:
        raise ValueError("Gateway child locator has no exact repository and immutable commit")
    if (config.get("schema_version") != 1
            or lock.get("schema_version") != 1
            or lock.get("document_type") != "gateway_agent_skill_lock"
            or lock.get("skill") != "github-agent-gateway"
            or not isinstance(source, dict)
            or source.get("repository_config") != ".github/agent-gateway.json"
            or source.get("ref_field") != "gateway_ref"
            or source.get("ref") != ref
            or source.get("path") != "skills/github-agent-gateway/SKILL.md"
            or source.get("version_file") != "VERSION"):
        raise ValueError("Gateway child locator and Skill lock do not bind the same immutable source")
    actual = version_reader(repository, ref)
    if config.get("gateway_skill_version") != actual or lock.get("version") != actual:
        raise ValueError(
            "Gateway child Skill lock mismatch: "
            f"locator={config.get('gateway_skill_version')!r}, "
            f"lock={lock.get('version')!r}, pinned Gateway VERSION={actual!r}"
        )
    if version_tuple(actual) < version_tuple(MIN_GATEWAY_CHILD_VERSION):
        raise ValueError(
            f"pinned Gateway VERSION {actual!r} is below minimum supported "
            f"Gateway Child version {MIN_GATEWAY_CHILD_VERSION}"
        )
    gateway = manifest.get("gateway") if isinstance(manifest, dict) else None
    desired = manifest.get("desired_state") if isinstance(manifest, dict) else None
    components = desired.get("components") if isinstance(desired, dict) else None
    component = components.get("github-agent-gateway") if isinstance(components, dict) else None
    expected_gateway = {
        "repository": repository,
        "commit": ref,
        "repository_id": config.get("gateway_repository_id"),
        "app_id": config.get("gateway_app_id"),
        "visibility": config.get("gateway_visibility"),
        "skill_version": actual,
    }
    if (not isinstance(gateway, dict)
            or any(gateway.get(key) != value for key, value in expected_gateway.items())
            or not isinstance(component, dict)
            or component.get("repository") != repository
            or component.get("commit") != ref
            or component.get("version") != actual
            or component.get("channel") != "stable"):
        raise ValueError("Bootstrap manifest Gateway pin disagrees with the immutable child locator and Skill lock")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    version = validate_gateway_child_pin(args.repo_root.resolve())
    print(f"Gateway Child pin verified: {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
