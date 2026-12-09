#!/usr/bin/env python3
"""Fail-closed validation of the human operator allowed to initialize Task-v1 identity."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def validate_initiator(
    event: dict[str, Any],
    *,
    repository: str,
    actor_login: str,
    actor_id: str | int,
    ref: str,
    default_branch: str,
    permission: str | None,
) -> int:
    """Return the initiating human's numeric ID only after all trusted context agrees."""
    if isinstance(actor_id, bool) or not re.fullmatch(r"[1-9][0-9]*", str(actor_id)):
        raise ValueError("missing or invalid initiating human actor ID")
    numeric_id = int(actor_id)
    if not isinstance(actor_login, str) or not re.fullmatch(r"[A-Za-z0-9-]+", actor_login):
        raise ValueError("missing or invalid initiating actor login")
    if not isinstance(event, dict):
        raise ValueError("GitHub workflow event payload is malformed")

    sender = event.get("sender")
    if not isinstance(sender, dict) or sender.get("type") != "User":
        raise ValueError("only a human GitHub User may initialize trusted identity")
    if type(sender.get("id")) is not int or sender["id"] != numeric_id:
        raise ValueError("GitHub event sender ID does not match the workflow actor ID")
    if not isinstance(sender.get("login"), str) or sender["login"].casefold() != actor_login.casefold():
        raise ValueError("GitHub event sender login does not match the workflow actor login")

    target = event.get("repository")
    if not isinstance(target, dict):
        raise ValueError("workflow event has no destination repository identity")
    full_name = target.get("full_name")
    if not isinstance(full_name, str) or full_name.casefold() != repository.casefold():
        raise ValueError("workflow event repository does not match the destination repository")
    if target.get("fork") is not False:
        raise ValueError("template initialization is not allowed from a fork repository")
    if target.get("default_branch") != default_branch:
        raise ValueError("event and live repository default-branch identities do not match")
    if not isinstance(default_branch, str) or not default_branch:
        raise ValueError("destination default branch is unavailable")
    if ref != f"refs/heads/{default_branch}":
        raise ValueError("workflow must be dispatched from the destination default branch")

    # GITHUB_TOKEN does not expose an Administration permission scope. For the
    # zero-secret workflow path, prove ownership by matching the human sender to
    # a Personal repository owner. Organization-owned repositories use the
    # local wrapper, which can read the authenticated user's viewerPermission.
    owner = target.get("owner")
    if not isinstance(owner, dict) or owner.get("type") != "User":
        raise ValueError("Actions enrollment supports Personal-owned repositories only; use the local initializer as an Organization repository admin")
    if type(owner.get("id")) is not int or owner["id"] != numeric_id:
        raise ValueError("only the Personal repository owner may initialize trusted identity through Actions")
    if not isinstance(owner.get("login"), str) or owner["login"].casefold() != actor_login.casefold():
        raise ValueError("initiating human is not the Personal repository owner")

    if permission != "admin":
        raise ValueError("initiating human must have verified repository admin permission")
    return numeric_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event-path", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--actor-login", required=True)
    parser.add_argument("--actor-id", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--permission", required=True)
    args = parser.parse_args()
    try:
        event = json.loads(args.event_path.read_text(encoding="utf-8"))
        actor_id = validate_initiator(
            event,
            repository=args.repository,
            actor_login=args.actor_login,
            actor_id=args.actor_id,
            ref=args.ref,
            default_branch=args.default_branch,
            permission=args.permission,
        )
        print(actor_id)
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Bootstrap identity validation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
