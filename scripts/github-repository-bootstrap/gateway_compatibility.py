"""Read-only validation of the Bootstrap-managed Gateway integration workflow contract."""
from __future__ import annotations
import hashlib
import re
from typing import Mapping, Any

REQUIRED = {
    '.github/workflows/agent-task.yml': {
        'inputs': ('gateway_request_id', 'gateway_source_issue_number', 'gateway_requester_id', 'gateway_requester_login', 'task_body'),
        'run_name': True, 'markers': ('agent-task:v1', 'gateway-request:v1'),
        'top_permissions': {'contents': 'read'},
        'job_permissions': {'validate': {'contents': 'read'}},
    },
    '.github/workflows/initialize-template.yml': {
        'inputs': ('gateway_request_id', 'gateway_permission_issue_number', 'gateway_source_issue_number', 'gateway_requester_id', 'gateway_requester_login'),
        'run_name': True, 'markers': ('gateway_permission_issue_number', 'gateway_source_issue_number'),
        'top_permissions': {'contents': 'read'},
        'job_permissions': {'validate-preview': {'contents': 'read'}, 'create-pr': {'contents': 'write', 'issues': 'write', 'pull-requests': 'write'}},
    },
    '.github/workflows/template-update.yml': {
        'inputs': ('gateway_request_id', 'source_sha'),
        'run_name': True, 'markers': ('Target-local Bootstrap template updates are retired',),
        'top_permissions': {'contents': 'read'},
        'job_permissions': {'retired': {'contents': 'read'}},
    },
}

def _block_after(text: str, pattern: str, *, stop_indent: int = 0) -> str | None:
    match = re.search(pattern, text, re.MULTILINE)
    if match is None: return None
    tail = text[match.end():]
    offset = 0
    for line in tail.splitlines(keepends=True):
        if line.strip() and len(line) - len(line.lstrip()) <= stop_indent:
            return tail[:offset]
        offset += len(line)
    return tail
def _permissions(block: str | None) -> dict[str, str]:
    if block is None: return {}
    return {match.group(1): match.group(2) for match in re.finditer(r"(?m)^\s{2,8}([a-z][a-z-]*):\s*(read|write|none)\s*$", block)}

def validate_gateway_workflow_contract(source_files: Mapping[str, bytes]) -> dict[str, Any]:
    checks = []
    errors = []
    for path, contract in REQUIRED.items():
        raw = source_files.get(path)
        if not isinstance(raw, bytes):
            errors.append({'code': 'GATEWAY_WORKFLOW_MISSING', 'path': path, 'message': 'Required Bootstrap-managed workflow is absent from the selected immutable source profile.'})
            checks.append({"path": path, "status": "BLOCKED", "sha256": None})
            continue
        try: text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append({'code': 'GATEWAY_WORKFLOW_ENCODING_INVALID', 'path': path, 'message': 'Workflow is not valid UTF-8.'})
            checks.append({"path": path, "status": "BLOCKED", "sha256": hashlib.sha256(raw).hexdigest()})
            continue
        missing = []
        dispatch = _block_after(text, r"^  workflow_dispatch:\s*$", stop_indent=0)
        if dispatch is None: missing.append("workflow_dispatch")
        else:
            for name in contract["inputs"]:
                if not re.search(r"(?m)^      " + re.escape(name) + r":\s*$", dispatch): missing.append("input:" + name)
        if contract["run_name"] and not re.search(r"(?m)^run-name:.*\$\{\{\s*inputs\.gateway_request_id\s*\}\}", text):
            missing.append("run-name:gateway_request_id")
        for marker in contract["markers"]:
            if marker not in text: missing.append("lifecycle:" + marker)
        top = _permissions(_block_after(text, r"^permissions:\s*$", stop_indent=0))
        for key, value in contract["top_permissions"].items():
            if top.get(key) != value: missing.append("top-permission:" + key + "=" + value)
        for job, expected in contract["job_permissions"].items():
            job_block = _block_after(text, r"^  " + re.escape(job) + r":\s*$", stop_indent=2)
            job_perms = _permissions(_block_after(job_block or "", r"^    permissions:\s*$", stop_indent=4))
            for key, value in expected.items():
                if job_perms.get(key) != value: missing.append("job-permission:" + job + ":" + key + "=" + value)
        digest = hashlib.sha256(raw).hexdigest()
        checks.append({"path": path, "status": "READY" if not missing else "BLOCKED", "sha256": digest, "missing": missing})
        for item in missing:
            errors.append({'code': 'GATEWAY_WORKFLOW_CONTRACT_MISMATCH', 'path': path, 'check': item, 'message': 'Bootstrap-managed Gateway workflow does not satisfy the declared v1 input, lifecycle, or least-privilege permission contract.'})
    return {"contract_version": 1, "status": "READY" if not errors else "BLOCKED", "checks": checks, "errors": errors}

