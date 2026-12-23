#!/usr/bin/env python3
"""Fail closed when the pinned Gateway Child Skill lock disagrees with Gateway VERSION."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


def read_gateway_version(repository: str, ref: str) -> str:
    url = f"https://raw.githubusercontent.com/{repository}/{ref}/VERSION"
    request = Request(url, headers={"Accept": "text/plain", "User-Agent": "github-repository-bootstrap-release-validator"})
    with urlopen(request, timeout=15) as response:
        version = response.read().decode("utf-8").strip()
    if not version:
        raise ValueError("pinned Gateway VERSION is empty")
    return version


def validate_gateway_child_pin(root: Path, version_reader=read_gateway_version) -> str:
    config = json.loads((root / ".github/agent-gateway.json").read_text(encoding="utf-8"))
    lock = json.loads((root / ".github/agent-gateway-skill.json").read_text(encoding="utf-8"))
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
