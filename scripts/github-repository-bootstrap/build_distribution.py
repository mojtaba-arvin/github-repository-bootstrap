#!/usr/bin/env python3
"""Build a reproducible, tag-bound source distribution for Bootstrap releases."""

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


class DistributionError(ValueError):
    """Raised when the requested source tag cannot be distributed safely."""


def _git(repo_root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or error.stdout.strip()
        raise DistributionError(f"git {' '.join(args)} failed: {detail}") from error
    return result.stdout.strip()


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build_distribution(repo_root: Path, tag: str, output_dir: Path) -> dict[str, Any]:
    """Build deterministic archives and checksum metadata for the exact tag commit."""
    repo_root = repo_root.resolve()
    output_dir = output_dir.resolve()
    if not tag.startswith("v") or tag != tag.strip():
        raise DistributionError("tag must be an exact v-prefixed version tag")

    try:
        output_dir.relative_to(repo_root)
    except ValueError:
        pass
    else:
        raise DistributionError("output directory must be outside the source checkout")

    if _git(repo_root, "status", "--porcelain"):
        raise DistributionError("source checkout must be clean before distribution")

    version = (repo_root / "VERSION").read_text(encoding="utf-8").strip()
    if not version or tag != f"v{version}":
        raise DistributionError(
            f"tag {tag!r} must exactly match VERSION as 'v{version}'"
        )

    tag_commit = _git(repo_root, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    head_commit = _git(repo_root, "rev-parse", "HEAD")
    if tag_commit != head_commit:
        raise DistributionError(
            f"tag {tag} resolves to {tag_commit}, but checkout HEAD is {head_commit}"
        )

    if output_dir.exists() and any(output_dir.iterdir()):
        raise DistributionError("output directory must be empty")
    output_dir.mkdir(parents=True, exist_ok=True)

    prefix = f"github-repository-bootstrap-{version}/"
    tar_payload = subprocess.run(
        ["git", "archive", "--format=tar", f"--prefix={prefix}", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
    ).stdout
    zip_payload = subprocess.run(
        ["git", "archive", "--format=zip", f"--prefix={prefix}", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
    ).stdout

    tar_name = f"github-repository-bootstrap-{version}.tar.gz"
    zip_name = f"github-repository-bootstrap-{version}.zip"
    artifacts = {
        tar_name: gzip.compress(tar_payload, compresslevel=9, mtime=0),
        zip_name: zip_payload,
    }
    artifact_records = []
    for name, payload in sorted(artifacts.items()):
        (output_dir / name).write_bytes(payload)
        media_type = "application/gzip" if name.endswith(".gz") else "application/zip"
        artifact_records.append(
            {
                "name": name,
                "media_type": media_type,
                "size_bytes": len(payload),
                "sha256": _sha256(payload),
            }
        )

    manifest = {
        "schema_version": 1,
        "product": "github-repository-bootstrap",
        "version": version,
        "tag": tag,
        "source_commit": head_commit,
        "distribution": "source",
        "artifacts": artifact_records,
    }
    manifest_payload = (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    (output_dir / "release-manifest.json").write_bytes(manifest_payload)

    bootstrap_manifest_path = repo_root / "bootstrap-manifest.json"
    if not bootstrap_manifest_path.is_file():
        raise DistributionError("bootstrap-manifest.json is required for compatibility metadata")
    try:
        bootstrap_manifest = json.loads(bootstrap_manifest_path.read_text(encoding="utf-8"))
        component = bootstrap_manifest["desired_state"]["components"]["github-repository-bootstrap"]
        functional_source_commit = component["commit"]
        manifest_schema_versions = component["contracts"]["manifest_schemas"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise DistributionError(
            "bootstrap-manifest.json lacks the canonical Bootstrap component compatibility contract"
        ) from error
    if component.get("repository") != "mojtaba-arvin/github-repository-bootstrap":
        raise DistributionError("Bootstrap component repository identity is inconsistent")
    if component.get("version") != version:
        raise DistributionError("Bootstrap component version does not match VERSION")
    if not isinstance(functional_source_commit, str) or len(functional_source_commit) != 40:
        raise DistributionError("Bootstrap functional source commit must be a full Git SHA")
    try:
        _git(repo_root, "cat-file", "-e", f"{functional_source_commit}^{{commit}}")
    except DistributionError as error:
        raise DistributionError("Bootstrap functional source commit is not present in the tag checkout") from error
    if not isinstance(manifest_schema_versions, list) or not manifest_schema_versions:
        raise DistributionError("Bootstrap manifest schema compatibility must be a non-empty list")

    compatibility = {
        "descriptor_schema_version": 1,
        "component": "github-repository-bootstrap",
        "version": version,
        "channel": "stable",
        "tag": tag,
        "tag_commit": tag_commit,
        "functional_source_commit": functional_source_commit,
        "manifest_schema_versions": manifest_schema_versions,
        "gateway_compatibility": {
            "channel": "existing_consumer_template_update",
            "operations": [
                "bootstrap.adoption.template_update_preview",
                "bootstrap.adoption.template_update_apply",
            ],
            "request_protocol": "gateway-request:v1",
            "status": "PENDING_GATEWAY",
        },
        "release_url": (
            "https://github.com/mojtaba-arvin/github-repository-bootstrap/releases/tag/"
            + tag
        ),
    }
    compatibility_payload = (
        json.dumps(compatibility, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    (output_dir / "bootstrap-compatibility.json").write_bytes(compatibility_payload)

    checksum_names = sorted([*artifacts, "release-manifest.json", "bootstrap-compatibility.json"])
    checksum_lines = [
        f"{_sha256((output_dir / name).read_bytes())}  {name}"
        for name in checksum_names
    ]
    (output_dir / "SHA256SUMS").write_text(
        "\n".join(checksum_lines) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="exact existing v-prefixed tag")
    parser.add_argument(
        "--repo-root", type=Path, default=Path.cwd(), help="tag checkout root"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="empty output directory outside checkout",
    )
    args = parser.parse_args()
    try:
        manifest = build_distribution(args.repo_root, args.tag, args.output_dir)
    except (OSError, DistributionError, subprocess.CalledProcessError) as error:
        print(f"distribution build failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Built {manifest['tag']} source distribution from "
        f"{manifest['source_commit']} ({len(manifest['artifacts'])} archives)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
