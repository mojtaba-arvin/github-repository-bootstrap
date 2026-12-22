import unittest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/github-repository-bootstrap'))
from gateway_compatibility import validate_gateway_workflow_contract

class GatewayWorkflowCompatibilityTests(unittest.TestCase):
    def fixtures(self):
        return {
            '.github/workflows/agent-task.yml': b'''run-name: Agent / ${{ inputs.gateway_request_id }}
on:
  workflow_dispatch:
    inputs:
      gateway_request_id:
      gateway_source_issue_number:
      gateway_requester_id:
      gateway_requester_login:
      task_body:
permissions:
  contents: read
jobs:
  validate:
    permissions:
      contents: read
agent-task:v1 gateway-request:v1
''',
            '.github/workflows/initialize-template.yml': b'''run-name: Init / ${{ inputs.gateway_request_id }}
on:
  workflow_dispatch:
    inputs:
      gateway_request_id:
      gateway_permission_issue_number:
      gateway_source_issue_number:
      gateway_requester_id:
      gateway_requester_login:
permissions:
  contents: read
jobs:
  validate-preview:
    permissions:
      contents: read
  create-pr:
    permissions:
      contents: write
      issues: write
      pull-requests: write
gateway_permission_issue_number gateway_source_issue_number
''',
            '.github/workflows/template-update.yml': b'''run-name: Update / ${{ inputs.gateway_request_id }}
on:
  workflow_dispatch:
    inputs:
      gateway_request_id:
      source_sha:
permissions:
  contents: read
jobs:
  retired:
    permissions:
      contents: read
Target-local Bootstrap template updates are retired
''',
        }

    def test_checked_in_bootstrap_workflows_satisfy_contract(self):
        root = Path(__file__).resolve().parents[1]
        files = {path: (root / path).read_bytes() for path in (
            '.github/workflows/agent-task.yml',
            '.github/workflows/initialize-template.yml',
            '.github/workflows/template-update.yml',
        )}
        result = validate_gateway_workflow_contract(files)
        self.assertEqual(result['status'], 'READY', result['errors'])

    def test_compatibility_evidence_is_added_before_canonical_preview_digest(self):
        source = (ROOT / 'scripts/github-repository-bootstrap/template_update.py').read_text()
        self.assertIn('plan[\"gateway_compatibility\"] = gateway_compatibility', source)
        self.assertLess(source.index('plan[\"gateway_compatibility\"] = gateway_compatibility'), source.index('canonical = canonical_plan_document('))
    def test_valid_gateway_workflows_are_ready_and_bound_to_blob_digests(self):
        result = validate_gateway_workflow_contract(self.fixtures())
        self.assertEqual(result['status'], 'READY')
        self.assertEqual(len(result['checks']), 3)
        self.assertTrue(all(len(item['sha256']) == 64 for item in result['checks']))

    def test_missing_workflow_is_blocked(self):
        files = self.fixtures()
        del files['.github/workflows/agent-task.yml']
        result = validate_gateway_workflow_contract(files)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn('GATEWAY_WORKFLOW_MISSING', {item['code'] for item in result['errors']})

    def test_missing_dispatch_input_is_blocked(self):
        files = self.fixtures()
        files['.github/workflows/agent-task.yml'] = files['.github/workflows/agent-task.yml'].replace(b'      task_body:', b'      removed_task_body:')
        result = validate_gateway_workflow_contract(files)
        self.assertIn('input:task_body', result['checks'][0]['missing'])

    def test_missing_job_permission_is_blocked_without_escalation(self):
        files = self.fixtures()
        files['.github/workflows/initialize-template.yml'] = files['.github/workflows/initialize-template.yml'].replace(b'      issues: write\n', b'')
        result = validate_gateway_workflow_contract(files)
        initialize = next(item for item in result['checks'] if item['path'].endswith('initialize-template.yml'))
        self.assertIn('job-permission:create-pr:issues=write', initialize['missing'])

if __name__ == '__main__': unittest.main()
