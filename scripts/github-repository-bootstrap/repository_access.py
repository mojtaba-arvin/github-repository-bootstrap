"""Shared GitHub repository reads and Git Database operations for Bootstrap engines."""
from __future__ import annotations
import json
import re
from pathlib import PurePosixPath
from github_api_client import current_github_api_client
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

class GitHubAPIError(ValueError):
    """Safe, stable API failure carrying an allowlisted HTTP status code."""

    def __init__(self, message: str, status_code: int | None = None):
        if status_code is None:
            match = re.search(r"\bHTTP\s+(401|403|404|409|422|429)\b", str(message))
            status_code = int(match.group(1)) if match else None
        self.status_code = status_code
        super().__init__(str(message))

def api(method: str, endpoint: str, payload: dict | None = None):
    """Execute one reviewed Git Database write through the injected client."""
    if method != "POST" or not any(part in endpoint for part in ("/git/blobs", "/git/trees", "/git/commits", "/git/refs")):
        raise ValueError("REST fallback is restricted to Git Database writes needed to preserve file modes")
    try:
        return current_github_api_client().rest(method, endpoint, payload)
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc

def api_get_compare(repository: str, base_sha: str, head_sha: str) -> dict:
    """Read one exact commit comparison for merge-base and changed-file discovery."""
    if (
        not valid_repository(repository)
        or not SHA_RE.fullmatch(base_sha or "")
        or not SHA_RE.fullmatch(head_sha or "")
    ):
        raise ValueError("commit comparison requires an exact repository and immutable commit SHAs")
    endpoint = f"repos/{repository}/compare/{base_sha}...{head_sha}"
    try:
        result = current_github_api_client().rest("GET", endpoint)
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(result, dict):
        raise GitHubAPIError("GitHub compare response is not an object")
    return result

def api_patch_ref(repository: str, branch: str, sha: str) -> dict:
    """Advance one existing branch using GitHub's non-force fast-forward ref update."""
    if (
        not valid_repository(repository)
        or not isinstance(branch, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", branch)
        or ".." in branch.split("/")
        or not SHA_RE.fullmatch(sha or "")
    ):
        raise ValueError("fast-forward ref update requires a safe branch name and immutable commit SHA")
    endpoint = f"repos/{repository}/git/refs/heads/{branch}"
    try:
        result = current_github_api_client().rest(
            "PATCH", endpoint, {"sha": sha, "force": False}
        )
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(result, dict) or (result.get("object") or {}).get("sha") != sha:
        raise GitHubAPIError("GitHub did not confirm the requested fast-forward ref update")
    return result

def api_get_repository_rulesets(repository: str) -> list[dict]:
    """Read a bounded list of repository ruleset identities for merge-policy inspection."""
    if not valid_repository(repository):
        raise ValueError("ruleset inventory requires an exact owner/name repository")
    endpoint = f"repos/{repository}/rulesets?per_page=100"
    try:
        result = current_github_api_client().rest("GET", endpoint)
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(result, list) or len(result) >= 100:
        raise GitHubAPIError("repository ruleset inventory is invalid or exceeds the complete 100-item bound")
    if any(not isinstance(item, dict) for item in result):
        raise GitHubAPIError("repository ruleset inventory contains an invalid entry")
    return result


def api_get_repository_ruleset(repository: str, ruleset_id: int) -> dict:
    """Read one exact ruleset including its branch conditions and rules."""
    if not valid_repository(repository) or type(ruleset_id) is not int or ruleset_id <= 0:
        raise ValueError("ruleset detail requires an exact repository and positive ruleset ID")
    endpoint = f"repos/{repository}/rulesets/{ruleset_id}"
    try:
        result = current_github_api_client().rest("GET", endpoint)
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(result, dict) or result.get("id") != ruleset_id:
        raise GitHubAPIError("GitHub ruleset detail did not match the requested ruleset ID")
    return result


def graphql(query: str, variables: dict) -> dict:
    """Execute a bounded GraphQL operation through the caller-injected client."""
    try:
        data = current_github_api_client().graphql(query, variables)
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(data, dict):
        raise GitHubAPIError("GitHub GraphQL client returned no data object")
    return data

def create_pull_request_rest(
    repository: str,
    *,
    title: str,
    body: str,
    head: str,
    base: str,
) -> dict:
    """Create a PR through the injected client and validate its exact identity."""
    if not valid_repository(repository):
        raise ValueError("repository must use owner/name form")
    try:
        response = current_github_api_client().rest(
            "POST",
            f"repos/{repository}/pulls",
            {"title": title, "body": body, "head": head, "base": base},
        )
    except (RuntimeError, ValueError) as exc:
        raise GitHubAPIError(str(exc), status_code=getattr(exc, "status_code", None)) from exc
    if not isinstance(response, dict):
        raise GitHubAPIError("GitHub REST pull-request creation returned no object")
    number = response.get("number")
    html_url = response.get("html_url")
    head_ref = (response.get("head") or {}).get("ref")
    base_ref = (response.get("base") or {}).get("ref")
    if type(number) is not int or not isinstance(html_url, str) or head_ref != head or base_ref != base:
        raise GitHubAPIError("GitHub REST pull-request response did not match the requested head/base")
    return response

def repository_snapshot(repository: str, *, graphql_fn=None) -> dict:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){id nameWithOwner isArchived isDisabled mergeCommitAllowed squashMergeAllowed rebaseMergeAllowed defaultBranchRef{name target{oid}}}}",
        {"owner": owner, "name": name},
    )
    snapshot = data.get("repository")
    if not isinstance(snapshot, dict):
        raise ValueError(f"repository is unavailable: {repository}")
    return snapshot

def graphql_commit(repository: str, expression: str, *, graphql_fn=None) -> dict:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$expression:String!){repository(owner:$owner,name:$name){object(expression:$expression){... on Commit{oid message tree{oid} parents(first:2){nodes{oid}}}}}}",
        {"owner": owner, "name": name, "expression": expression},
    )
    commit = (data.get("repository") or {}).get("object")
    if not isinstance(commit, dict) or not SHA_RE.fullmatch(str(commit.get("oid", ""))):
        raise ValueError(f"commit object is unavailable: {repository}@{expression}")
    return commit

def graphql_ref(repository: str, qualified_name: str, *, graphql_fn=None) -> dict | None:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$ref:String!){repository(owner:$owner,name:$name){ref(qualifiedName:$ref){name target{oid ... on Commit{parents(first:1){nodes{oid}}}}}}}",
        {"owner": owner, "name": name, "ref": qualified_name},
    )
    return (data.get("repository") or {}).get("ref")

def graphql_tree_entries(repository: str, tree_oid: str, *, graphql_fn=None) -> list[dict]:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$oid:GitObjectID!){repository(owner:$owner,name:$name){object(oid:$oid){... on Tree{entries{name mode type oid}}}}}",
        {"owner": owner, "name": name, "oid": tree_oid},
    )
    tree = (data.get("repository") or {}).get("object")
    if not isinstance(tree, dict) or not isinstance(tree.get("entries"), list):
        raise ValueError("GitHub GraphQL did not return a complete tree")
    return tree["entries"]

def graphql_blob_text(repository: str, blob_oid: str, *, graphql_fn=None) -> bytes:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$oid:GitObjectID!){repository(owner:$owner,name:$name){object(oid:$oid){... on Blob{text}}}}",
        {"owner": owner, "name": name, "oid": blob_oid},
    )
    blob = (data.get("repository") or {}).get("object")
    if not isinstance(blob, dict) or not isinstance(blob.get("text"), str):
        raise ValueError("GitHub GraphQL did not return a UTF-8 text blob")
    return blob["text"].encode("utf-8")

def graphql_open_issues(repository: str, marker: str, *, graphql_fn=None) -> list[dict]:
    call_graphql = graphql_fn or graphql
    data = call_graphql(
        "query($query:String!){search(query:$query,type:ISSUE,first:10){nodes{... on Issue{number body}}}}",
        {"query": f"repo:{repository} is:issue is:open \"{marker}\""},
    )
    nodes = ((data.get("search") or {}).get("nodes") or [])
    return [item for item in nodes if marker in (item.get("body") or "")]

def graphql_open_pulls(repository: str, branch: str, base: str, *, graphql_fn=None) -> list[dict]:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$head:String!,$base:String!){repository(owner:$owner,name:$name){pullRequests(first:100,states:OPEN,headRefName:$head,baseRefName:$base){nodes{number url body headRefName headRefOid baseRefName}}}}",
        {"owner": owner, "name": name, "head": branch, "base": base},
    )
    return ((data.get("repository") or {}).get("pullRequests") or {}).get("nodes", [])

def graphql_pull(repository: str, number: int, *, graphql_fn=None) -> dict:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    data = call_graphql(
        "query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest(number:$number){number url body state isDraft headRefOid baseRefName baseRefOid headRefName headRepository{nameWithOwner} baseRepository{nameWithOwner}}}}",
        {"owner": owner, "name": name, "number": number},
    )
    pull = (data.get("repository") or {}).get("pullRequest")
    if not isinstance(pull, dict):
        raise ValueError("GitHub GraphQL could not read the created pull request")
    return pull

def graphql_issue(repository: str, number: int, *, graphql_fn=None) -> dict:
    call_graphql = graphql_fn or graphql
    owner, name = repository.split("/", 1)
    if type(number) is not int or number <= 0:
        raise ValueError("tracking Issue number must be a positive integer")
    data = call_graphql(
        "query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){issue(number:$number){number state body}}}",
        {"owner": owner, "name": name, "number": number},
    )
    issue = (data.get("repository") or {}).get("issue")
    if not isinstance(issue, dict):
        raise ValueError("GitHub GraphQL could not read the tracking Issue")
    return issue

def valid_repository(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value))

def valid_relative_path(value: str) -> bool:
    """Accept one canonical repository file path, never a traversal or directory."""
    if not isinstance(value, str) or not value or value.endswith("/") or "\\" in value or "\x00" in value:
        return False
    path = PurePosixPath(value)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and path.as_posix() == value
        and all(part not in ("", ".", "..") for part in path.parts)
    )

def decode_blob(repository: str, entry: dict, cache: dict[str, bytes], *, graphql_fn=None) -> bytes:
    if entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755"):
        raise ValueError("managed source/destination entry is not a regular Git blob")
    blob_oid = entry.get("oid") or entry.get("sha")
    if not isinstance(blob_oid, str) or not SHA_RE.fullmatch(blob_oid):
        raise ValueError("Git tree returned an invalid blob OID")
    if blob_oid not in cache:
        cache[blob_oid] = graphql_blob_text(repository, blob_oid, graphql_fn=graphql_fn)
    return cache[blob_oid]

def tree_map(repository: str, commit_sha: str, paths: set[str] | None = None, *, graphql_fn=None) -> tuple[str, dict[str, dict]]:
    """Read only explicitly requested paths; never inventory an entire consumer repository."""
    call_graphql = graphql_fn or graphql
    commit = graphql_commit(repository, commit_sha, graphql_fn=call_graphql)
    tree_oid = commit.get("tree", {}).get("oid")
    if not isinstance(tree_oid, str) or not SHA_RE.fullmatch(tree_oid):
        raise ValueError("GitHub GraphQL commit has no valid root tree")
    if paths is None:
        raise ValueError("tree_map requires an explicit bounded set of paths")
    entries: dict[str, dict] = {}
    directory_cache: dict[str, dict[str, dict]] = {}

    def children(directory_oid: str) -> dict[str, dict]:
        if directory_oid not in directory_cache:
            mapped = {}
            for item in graphql_tree_entries(repository, directory_oid, graphql_fn=call_graphql):
                name = item.get("name")
                if not isinstance(name, str) or "/" in name or name in ("", ".", ".."):
                    raise ValueError("GitHub GraphQL tree returned an unsafe path entry")
                raw_mode = item.get("mode")
                # GraphQL exposes TreeEntry.mode as an integer (the decimal
                # representation of the Git octal mode), unlike REST Git Trees.
                # Normalize it once so every consumer sees canonical octal text.
                mode = format(raw_mode, "o") if type(raw_mode) is int else raw_mode
                mapped[name] = {"name": name, "mode": mode, "type": str(item.get("type", "")).lower(), "oid": item.get("oid")}
            directory_cache[directory_oid] = mapped
        return directory_cache[directory_oid]

    for path in sorted(paths):
        if not valid_relative_path(path):
            raise ValueError(f"unsafe requested repository path: {path}")
        parts = path.split("/")
        directory_oid = tree_oid
        prefix = ""
        for index, part in enumerate(parts):
            item = children(directory_oid).get(part)
            if item is None:
                break
            prefix = f"{prefix}/{part}" if prefix else part
            entries[prefix] = {"path": prefix, "mode": item["mode"], "type": item["type"], "oid": item["oid"]}
            if index < len(parts) - 1:
                if item["type"] != "tree" or not isinstance(item["oid"], str) or not SHA_RE.fullmatch(item["oid"]):
                    break
                directory_oid = item["oid"]
    return tree_oid, entries

def load_json_blob(repository: str, entries: dict[str, dict], path: str, cache: dict[str, bytes], *, graphql_fn=None) -> dict:
    entry = entries.get(path)
    if entry is None:
        raise ValueError(f"required contract file is missing: {path}")
    try:
        return json.loads(decode_blob(repository, entry, cache, graphql_fn=graphql_fn))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"required contract file is invalid JSON: {path}") from exc

def resolve_commit(repository: str, commit_sha: str, *, graphql_fn=None) -> dict:
    if not SHA_RE.fullmatch(commit_sha):
        raise ValueError("source revision must be an immutable full commit SHA, not a branch or tag")
    commit = graphql_commit(repository, commit_sha, graphql_fn=graphql_fn)
    if commit.get("oid") != commit_sha:
        raise ValueError("GitHub did not resolve the exact requested source commit")
    return commit
