#!/usr/bin/env python3
"""Validate the identity fields of a GitHub Release payload before publication."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def validate_release_metadata(payload: Any) -> None:
    """Raise ValueError unless a GitHub Release title exactly matches its tag."""
    if not isinstance(payload, dict):
        raise ValueError("Release payload must be a JSON object")

    tag_name = payload.get("tag_name")
    release_name = payload.get("name")

    if not isinstance(tag_name, str) or not tag_name.strip():
        raise ValueError("Release payload must include a non-empty string tag_name")
    if not isinstance(release_name, str) or not release_name:
        raise ValueError("Release payload must include a non-empty string name")
    if release_name != tag_name:
        raise ValueError(
            f"Release title must exactly equal tag_name: "
            f"name={release_name!r}, tag_name={tag_name!r}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="GitHub Release JSON payload")
    args = parser.parse_args()

    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        validate_release_metadata(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(1, f"Invalid GitHub Release metadata: {exc}\n")

    print(f"Release title matches tag: {payload['tag_name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
