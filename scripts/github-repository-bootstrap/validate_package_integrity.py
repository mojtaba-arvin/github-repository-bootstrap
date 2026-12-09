#!/usr/bin/env python3
"""Validate distributable package dependency closure and Markdown integrity."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import posixpath
import re
import sys
from typing import Any
from urllib.parse import unquote, urlsplit

SCHEMA_VERSION = 1
PACKAGE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,127}$")
INLINE_LINK_RE = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)]+)\)")
REFERENCE_DEF_RE = re.compile(r"(?m)^\s{0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)")
REFERENCE_USE_RE = re.compile(r"(?<!!)\[[^\]]+\]\[([^\]]*)\]")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
HTML_ANCHOR_RE = re.compile(r"<a\s+(?:[^>]*?\s+)?id=[\"']([^\"']+)[\"']", re.I)
BACKTICK = chr(96)


def safe_repo_path(value: str) -> bool:
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value or "\x00" in value:
        return False
    return all(part not in ("", ".", "..") for part in value.split("/"))


def strip_code(text: str) -> str:
    lines = []
    fence_char = None
    fence_size = 0
    for line in text.splitlines():
        stripped = line.lstrip()
        marker_char = BACKTICK if stripped.startswith(BACKTICK) else "~"
        if stripped.startswith(BACKTICK * 3) or stripped.startswith("~~~"):
            marker = stripped[:len(stripped) - len(stripped.lstrip(marker_char))]
            if fence_char is None:
                fence_char, fence_size = marker[0], len(marker)
                lines.append("")
                continue
            if marker[0] == fence_char and len(marker) >= fence_size:
                fence_char, fence_size = None, 0
                lines.append("")
                continue
        if fence_char is None:
            lines.append(re.sub(BACKTICK + r"+.*?" + BACKTICK + r"+", "", line))
        else:
            lines.append("")
    return "\n".join(lines)


def heading_slug(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(BACKTICK + r"([^" + BACKTICK + r"]+)" + BACKTICK, r"\1", text)
    text = text.lower().strip()
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return re.sub(r"\s", "-", text)


def markdown_anchors(text: str) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = defaultdict(int)
    for line in strip_code(text).splitlines():
        match = HEADING_RE.match(line)
        if match:
            base = heading_slug(match.group(2))
            count = counts[base]
            counts[base] += 1
            anchors.add(base if count == 0 else f"{base}-{count}")
        anchors.update(HTML_ANCHOR_RE.findall(line))
    return anchors


def markdown_targets(text: str) -> tuple[list[str], list[str]]:
    clean = strip_code(text)
    definitions = {
        match.group(1).strip().lower(): match.group(2).strip().strip("<>")
        for match in REFERENCE_DEF_RE.finditer(clean)
    }
    unresolved = []
    for match in REFERENCE_USE_RE.finditer(clean):
        label = (match.group(1) or "").strip().lower()
        if label and label not in definitions:
            unresolved.append(label)
    targets = [match.group(1).strip().strip("<>").split()[0] for match in INLINE_LINK_RE.finditer(clean)]
    targets.extend(definitions.values())
    return targets, unresolved


def diagnostic(code: str, package: str, source: str | None, target: str | None, message: str) -> dict[str, Any]:
    return {"code": code, "package": package, "source": source, "target": target, "message": message}


def load_contract(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("contract_version") != SCHEMA_VERSION:
        raise ValueError("unsupported or malformed package contract version")
    packages = data.get("packages")
    if not isinstance(packages, list) or not packages:
        raise ValueError("contract packages must be a non-empty array")
    seen: set[str] = set()
    for package in packages:
        if not isinstance(package, dict):
            raise ValueError("package entry must be an object")
        package_id = package.get("id")
        if not isinstance(package_id, str) or not PACKAGE_ID_RE.fullmatch(package_id) or package_id in seen:
            raise ValueError(f"invalid or duplicate package id: {package_id!r}")
        seen.add(package_id)
        if type(package.get("version")) is not int or package["version"] < 1:
            raise ValueError(f"invalid package version: {package_id}")
        if not isinstance(package.get("members"), list) or not package["members"]:
            raise ValueError(f"package members must be non-empty: {package_id}")
        if not isinstance(package.get("dependencies"), list):
            raise ValueError(f"package dependencies must be an array: {package_id}")
        for member in package["members"]:
            if not isinstance(member, dict) or not safe_repo_path(member.get("path")):
                raise ValueError(f"invalid package member path: {package_id}:{member!r}")
        for dep in package["dependencies"]:
            if not isinstance(dep, dict) or dep.get("requirement") not in ("required", "optional"):
                raise ValueError(f"invalid dependency declaration: {package_id}:{dep!r}")
            if dep.get("kind") == "path":
                if not safe_repo_path(dep.get("path")):
                    raise ValueError(f"invalid dependency path: {package_id}:{dep!r}")
            elif dep.get("kind") == "package":
                if not isinstance(dep.get("package_id"), str) or not PACKAGE_ID_RE.fullmatch(dep["package_id"]):
                    raise ValueError(f"invalid package dependency: {package_id}:{dep!r}")
            else:
                raise ValueError(f"unknown dependency kind: {package_id}:{dep!r}")
    unknown = sorted({
        dep["package_id"]
        for package in packages for dep in package["dependencies"]
        if dep["kind"] == "package" and dep["package_id"] not in seen
    })
    if unknown:
        raise ValueError(f"unknown package dependencies: {', '.join(unknown)}")
    return data


def resolve_package(contract: dict[str, Any], package_id: str) -> tuple[set[str], list[dict[str, Any]]]:
    by_id = {package["id"]: package for package in contract["packages"]}
    if package_id not in by_id:
        raise ValueError(f"unknown selected package: {package_id}")
    included: set[str] = set()
    diagnostics: list[dict[str, Any]] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(current: str) -> None:
        if current in visiting:
            diagnostics.append(diagnostic("PACKAGE_DEPENDENCY_CYCLE", current, None, current, "package dependency cycle"))
            return
        if current in visited:
            return
        visiting.add(current)
        package = by_id[current]
        included.update(member["path"] for member in package["members"])
        for dep in sorted(package["dependencies"], key=lambda item: (item["kind"], item.get("package_id", item.get("path", "")), item["requirement"])):
            if dep["kind"] == "package":
                visit(dep["package_id"])
            else:
                included.add(dep["path"])
        visiting.remove(current)
        visited.add(current)

    visit(package_id)
    return included, diagnostics


def validate_package(
    contract: dict[str, Any],
    source_root: Path,
    destination_root: Path | None = None,
    selected_packages: list[str] | None = None,
    install_paths: set[str] | None = None,
    destination_files: dict[str, bytes] | None = None,
    invalid_destination_paths: set[str] | None = None,
) -> dict[str, Any]:
    package_ids = selected_packages or [package["id"] for package in contract["packages"]]
    destination_files = destination_files or {}
    invalid_destination_paths = invalid_destination_paths or set()
    all_diagnostics: list[dict[str, Any]] = []
    reports = []
    by_id = {package["id"]: package for package in contract["packages"]}
    for package_id in sorted(package_ids):
        try:
            included, resolution_diagnostics = resolve_package(contract, package_id)
        except ValueError as exc:
            all_diagnostics.append(diagnostic("PACKAGE_SELECTION_INVALID", package_id, None, None, str(exc)))
            continue
        all_diagnostics.extend(resolution_diagnostics)
        visited: set[str] = set()

        def collect(current: str) -> None:
            if current in visited:
                return
            visited.add(current)
            for dep in by_id[current]["dependencies"]:
                if dep["kind"] == "package":
                    collect(dep["package_id"])

        collect(package_id)
        members = {member["path"] for current in visited for member in by_id[current]["members"]}
        optional_paths = {dep["path"] for current in visited for dep in by_id[current]["dependencies"] if dep["kind"] == "path" and dep["requirement"] == "optional"}
        available: dict[str, tuple[str, bytes]] = {}
        for path in sorted(included):
            source_file = source_root / path
            destination_file = destination_root / path if destination_root else None
            source_is_installable = install_paths is None or path in members or path in install_paths
            if path in invalid_destination_paths and not (source_is_installable and source_file.is_file()):
                all_diagnostics.append(diagnostic("PACKAGE_FILE_UNSAFE", package_id, None, path, "destination dependency is not a regular readable file"))
            elif source_is_installable and source_file.is_file():
                available[path] = ("source", source_file.read_bytes())
            elif path in destination_files:
                available[path] = ("destination", destination_files[path])
            elif destination_file is not None and destination_file.is_file():
                available[path] = ("destination", destination_file.read_bytes())
            elif path in optional_paths:
                all_diagnostics.append(diagnostic("OPTIONAL_DEPENDENCY_MISSING", package_id, None, path, "optional dependency is absent from the final package filesystem"))
            else:
                all_diagnostics.append(diagnostic("PACKAGE_FILE_MISSING", package_id, None, path, "required package member/dependency is absent from the final package filesystem"))

        markdown_paths = [path for path in sorted(included) if path.lower().endswith((".md", ".markdown"))]
        for source_path in markdown_paths:
            item = available.get(source_path)
            if item is None:
                continue
            try:
                content = item[1].decode("utf-8")
            except UnicodeDecodeError:
                all_diagnostics.append(diagnostic("MARKDOWN_NOT_UTF8", package_id, source_path, None, "Markdown package file is not UTF-8"))
                continue
            targets, unresolved = markdown_targets(content)
            for label in unresolved:
                all_diagnostics.append(diagnostic("REFERENCE_DEFINITION_MISSING", package_id, source_path, label, "Markdown reference label has no definition"))
            anchor_cache: dict[str, set[str]] = {}
            for raw_target in targets:
                parsed = urlsplit(raw_target)
                if parsed.scheme:
                    if parsed.scheme in ("http", "https", "mailto"):
                        if parsed.scheme in ("http", "https") and not parsed.netloc:
                            all_diagnostics.append(diagnostic("EXTERNAL_LINK_MALFORMED", package_id, source_path, raw_target, "external URL has no host"))
                        elif parsed.scheme == "mailto" and not parsed.path:
                            all_diagnostics.append(diagnostic("EXTERNAL_LINK_MALFORMED", package_id, source_path, raw_target, "mailto URL has no address"))
                        continue
                    all_diagnostics.append(diagnostic("LINK_SCHEME_UNSUPPORTED", package_id, source_path, raw_target, "unsupported link scheme"))
                    continue
                if raw_target.startswith("//"):
                    if not parsed.netloc:
                        all_diagnostics.append(diagnostic("EXTERNAL_LINK_MALFORMED", package_id, source_path, raw_target, "protocol-relative URL has no host"))
                    continue
                raw_path = unquote(parsed.path)
                target_path = source_path if not raw_path else posixpath.normpath(posixpath.join(posixpath.dirname(source_path), raw_path))
                if target_path in ("..", ".") or target_path.startswith("../") or target_path.startswith("/"):
                    all_diagnostics.append(diagnostic("LINK_PATH_ESCAPES_PACKAGE", package_id, source_path, raw_target, "relative link escapes repository/package root"))
                    continue
                if target_path not in included:
                    all_diagnostics.append(diagnostic("LINK_TARGET_NOT_DECLARED", package_id, source_path, target_path, "local link target is not a member or explicit dependency of the selected package closure"))
                    continue
                target_item = available.get(target_path)
                if target_item is None:
                    all_diagnostics.append(diagnostic("LINK_TARGET_MISSING", package_id, source_path, target_path, "local link target is absent from the final package filesystem"))
                    continue
                anchor = unquote(parsed.fragment)
                if anchor:
                    try:
                        target_text = target_item[1].decode("utf-8")
                    except UnicodeDecodeError:
                        all_diagnostics.append(diagnostic("ANCHOR_TARGET_NOT_MARKDOWN", package_id, source_path, target_path, "anchor target is not UTF-8 text"))
                        continue
                    if not target_path.lower().endswith((".md", ".markdown")):
                        all_diagnostics.append(diagnostic("ANCHOR_TARGET_NOT_MARKDOWN", package_id, source_path, target_path, "heading anchors require a Markdown target"))
                    else:
                        anchors = anchor_cache.setdefault(target_path, markdown_anchors(target_text))
                        if anchor not in anchors:
                            all_diagnostics.append(diagnostic("ANCHOR_MISSING", package_id, source_path, f"{target_path}#{anchor}", "heading anchor does not exist in target Markdown file"))
        reports.append({"package": package_id, "included_paths": sorted(included), "markdown_files_checked": len(markdown_paths)})
    all_diagnostics.sort(key=lambda item: (item["package"], item["source"] or "", item["code"], item["target"] or "", item["message"]))
    blocking = [item for item in all_diagnostics if item["code"] != "OPTIONAL_DEPENDENCY_MISSING"]
    return {
        "status": "BLOCKED" if blocking else "READY",
        "contract_version": contract["contract_version"],
        "packages": reports,
        "diagnostics": all_diagnostics,
        "summary": {"packages": len(reports), "diagnostics": len(all_diagnostics), "included_paths": sum(len(item["included_paths"]) for item in reports)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--destination-root", type=Path)
    parser.add_argument("--package", action="append", dest="packages")
    args = parser.parse_args()
    try:
        contract = load_contract(args.contract)
        result = validate_package(contract, args.source_root.resolve(), args.destination_root.resolve() if args.destination_root else None, args.packages)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {"status": "BLOCKED", "diagnostics": [diagnostic("CONTRACT_INVALID", "*", None, None, str(exc))]}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
