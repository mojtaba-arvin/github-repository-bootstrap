"""Immutable local Bootstrap source-checkout verification and blob access."""
from __future__ import annotations
import json
import re
import subprocess
from pathlib import Path
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

def run_source_git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=False,
        check=False,
    )
    if check and result.returncode:
        raise ValueError(f"Bootstrap source checkout git command failed: {args[0]}")
    return result

class SourceCheckoutError(ValueError):
    """Stable, safe failure code for immutable Bootstrap source verification."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code

def verify_source_checkout(
    root: Path,
    source_repository: str,
    source_commit: str,
    default_branch: str,
) -> Path:
    if not SHA_RE.fullmatch(source_commit):
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "source revision must be an immutable full commit SHA")
    if not isinstance(default_branch, str) or not default_branch:
        raise SourceCheckoutError("SOURCE_DEFAULT_BRANCH_REF_MISSING", "Bootstrap default branch name is unavailable")
    root = root.resolve()
    try:
        top_level = run_source_git(root, "rev-parse", "--show-toplevel").stdout.decode().strip()
        if Path(top_level).resolve() != root:
            raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "source root must be the root of a Git checkout")
        head = run_source_git(root, "rev-parse", "HEAD").stdout.decode().strip()
        if head != source_commit:
            raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "source checkout HEAD does not match the requested immutable source SHA")
        origin = run_source_git(root, "remote", "get-url", "origin").stdout.decode().strip()
    except SourceCheckoutError:
        raise
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "Bootstrap source checkout metadata could not be verified") from exc
    normalized_origin = origin.rstrip("/").removesuffix(".git")
    normalized_origin = normalized_origin.replace("git@github.com:", "https://github.com/")
    normalized_origin = normalized_origin.replace("ssh://git@github.com/", "https://github.com/")
    expected_origin = f"https://github.com/{source_repository}"
    if normalized_origin.lower() != expected_origin.lower():
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "source checkout origin does not match the configured Bootstrap repository")

    default_ref = f"refs/remotes/origin/{default_branch}"
    ref_check = run_source_git(root, "check-ref-format", default_ref, check=False)
    if ref_check.returncode != 0:
        raise SourceCheckoutError("SOURCE_DEFAULT_BRANCH_REF_MISSING", "Bootstrap default branch does not resolve to a valid remote-tracking ref")
    ref_commit = run_source_git(root, "rev-parse", "--verify", "--quiet", f"{default_ref}^{{commit}}", check=False)
    if ref_commit.returncode != 0:
        raise SourceCheckoutError("SOURCE_DEFAULT_BRANCH_REF_MISSING", "Bootstrap default branch remote-tracking ref is missing from the source checkout")
    ancestry = run_source_git(root, "merge-base", "--is-ancestor", source_commit, default_ref, check=False)
    if ancestry.returncode == 1:
        raise SourceCheckoutError("SOURCE_COMMIT_NOT_ANCESTOR", "source commit is not an ancestor of the Bootstrap default branch")
    if ancestry.returncode != 0:
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "Bootstrap source ancestry could not be verified")
    return root

def verify_self_adoption_checkout(
    root: Path,
    source_repository: str,
    source_commit: str,
    candidate_commit: str,
) -> Path:
    """Verify a candidate checkout contains a published prior source commit."""
    if not SHA_RE.fullmatch(source_commit) or not SHA_RE.fullmatch(candidate_commit):
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "source and candidate must be immutable full commit SHAs")
    root = root.resolve()
    try:
        top_level = run_source_git(root, "rev-parse", "--show-toplevel").stdout.decode().strip()
        head = run_source_git(root, "rev-parse", "HEAD").stdout.decode().strip()
        origin = run_source_git(root, "remote", "get-url", "origin").stdout.decode().strip()
        source_object = run_source_git(root, "cat-file", "-e", f"{source_commit}^{{commit}}", check=False)
        ancestry = run_source_git(root, "merge-base", "--is-ancestor", source_commit, candidate_commit, check=False)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "self-adoption candidate checkout could not be verified") from exc
    if Path(top_level).resolve() != root or head != candidate_commit or source_object.returncode != 0:
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "candidate checkout must be at the exact candidate SHA and contain the source commit")
    normalized_origin = origin.rstrip("/").removesuffix(".git")
    normalized_origin = normalized_origin.replace("git@github.com:", "https://github.com/")
    normalized_origin = normalized_origin.replace("ssh://git@github.com/", "https://github.com/")
    if normalized_origin.lower() != f"https://github.com/{source_repository}".lower():
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "candidate checkout origin does not match the configured Bootstrap repository")
    if ancestry.returncode == 1:
        raise SourceCheckoutError("SOURCE_COMMIT_NOT_ANCESTOR", "published source release is not an ancestor of the candidate")
    if ancestry.returncode != 0:
        raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "self-adoption source ancestry could not be verified")
    return root

def local_source_tree_map(root: Path, commit_sha: str) -> tuple[str, dict[str, dict]]:
    tree_result = run_source_git(root, "rev-parse", f"{commit_sha}^{{tree}}")
    tree_sha = tree_result.stdout.decode().strip()
    if not SHA_RE.fullmatch(tree_sha):
        raise ValueError("local Bootstrap source commit has no valid root tree")
    listing = run_source_git(root, "ls-tree", "-r", "-z", "--full-tree", commit_sha).stdout
    entries: dict[str, dict] = {}
    for record in listing.split(b"\0"):
        if not record:
            continue
        try:
            metadata, raw_path = record.split(b"\t", 1)
            mode, kind, object_sha = metadata.decode("ascii").split(" ")
            path = raw_path.decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Bootstrap source tree contains an unsupported path entry") from exc
        entries[path] = {"path": path, "mode": mode, "type": kind, "sha": object_sha}
    return tree_sha, entries

def decode_local_source_blob(root: Path, entry: dict, cache: dict[str, bytes]) -> bytes:
    if entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755"):
        raise ValueError("managed Bootstrap source entry is not a regular Git blob")
    blob_sha = entry.get("sha")
    if not isinstance(blob_sha, str) or not SHA_RE.fullmatch(blob_sha):
        raise ValueError("local Bootstrap source tree returned an invalid blob SHA")
    if blob_sha not in cache:
        result = run_source_git(root, "cat-file", "blob", blob_sha)
        cache[blob_sha] = result.stdout
    return cache[blob_sha]

def load_local_source_json(root: Path, entries: dict[str, dict], path: str, cache: dict[str, bytes]) -> dict:
    entry = entries.get(path)
    if entry is None:
        raise ValueError(f"required Bootstrap source contract file is missing: {path}")
    try:
        return json.loads(decode_local_source_blob(root, entry, cache))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"required Bootstrap source contract file is invalid JSON: {path}") from exc
