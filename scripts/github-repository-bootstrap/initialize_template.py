#!/usr/bin/env python3
"""Network-free, deterministic transformation for a repository created from the Bootstrap template."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path

SOURCE = "mojtaba-arvin/github-repository-bootstrap"

def transform(root: Path, repository: str, default_branch: str, actor_id: int) -> dict[str, str]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must be OWNER/REPOSITORY")
    if repository.lower() == SOURCE.lower():
        raise ValueError("Refusing to initialize the source template repository itself")
    if not default_branch or default_branch.startswith("-"):
        raise ValueError("default_branch must be a non-empty branch name")
    if isinstance(actor_id, bool) or actor_id <= 0:
        raise ValueError("actor_id must be a positive numeric GitHub user ID")
    pp, mp = root/".github/agent-policy.json", root/"bootstrap-manifest.json"
    try:
        policy, manifest = json.loads(pp.read_text()), json.loads(mp.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to load destination policy/manifest: {exc}") from exc
    if not isinstance(policy, dict) or not isinstance(manifest, dict):
        raise ValueError("policy and manifest must be JSON objects")
    managed = manifest.get("desired_state", {}).get("managed_paths", {})
    if not isinstance(managed.get(".github/agent-policy.json"), dict):
        raise ValueError("manifest is missing the managed policy-path declaration")
    policy["trusted_actor_ids"] = [actor_id]
    policy_text = json.dumps(policy, indent=2) + "\n"
    manifest["repository"], manifest["default_branch"] = repository, default_branch
    manifest["creation"] = {"method": "github-template"}
    manifest["identity"] = {"trusted_actor_ids": [actor_id]}
    manifest["template_provenance"] = {"used": True, "source_repository": SOURCE}
    manifest["template_distribution"] = {"source": SOURCE, "repository_template_setting": "NOT_APPLICABLE_TO_DESTINATION"}
    manifest["desired_state"]["managed_paths"][".github/agent-policy.json"]["sha256"] = hashlib.sha256(policy_text.encode()).hexdigest()
    manifest["observed_state"] = {"status":"NOT_OBSERVED","observed_at":None,"repository":{},"managed_paths":{}}
    manifest["applied_state"] = {"status":"NOT_RECORDED","operations":[]}
    manifest["verification"] = {"last_verified_at":None,"state":"NOT_VERIFIED","evidence":{}}
    return {str(pp):policy_text, str(mp):json.dumps(manifest,indent=2)+"\n"}

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repository",required=True); p.add_argument("--default-branch",required=True)
    p.add_argument("--actor-id",required=True,type=int); p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    try:
        changes=transform(a.root,a.repository,a.default_branch,a.actor_id)
        if not a.apply:
            for path,content in changes.items(): print(f"--- {path} (preview) ---\n{content}",end="")
            print("\nPreview only; pass --apply to write changes."); return 0
        for path,content in changes.items():
            target=Path(path); tmp=target.with_name(target.name+".bootstrap-tmp")
            tmp.write_text(content,encoding="utf-8"); tmp.replace(target)
        print(f"Initialized {a.repository}; review and commit the two changed files."); return 0
    except (ValueError,OSError) as exc:
        print(str(exc),file=sys.stderr); return 1

if __name__=="__main__": raise SystemExit(main())
