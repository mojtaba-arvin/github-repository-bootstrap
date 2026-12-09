from __future__ import annotations
import importlib.util, json, tempfile, unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts/github-repository-bootstrap/initialize_template.py"
spec = importlib.util.spec_from_file_location("initialize_template", MODULE)
initializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(initializer)

class InitializerCoreTests(unittest.TestCase):
    def fixture(self, root):
        (root/".github").mkdir()
        (root/".github/agent-policy.json").write_text(json.dumps({"schema_version":1,"trusted_actor_ids":[]}))
        (root/"bootstrap-manifest.json").write_text(json.dumps({
            "schema_version":2,"verification":{"state":"AVAILABLE_VERIFIED","evidence":{"old":"evidence"}},
            "desired_state":{"managed_paths":{".github/agent-policy.json":{"sha256":"old"}}},
            "unrelated":{"preserve":True}}))
    def test_preview_is_deterministic_and_does_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.fixture(root); before=(root/"bootstrap-manifest.json").read_text()
            a=initializer.transform(root,"owner/project","main",1234)
            b=initializer.transform(root,"owner/project","main",1234)
            self.assertEqual(a,b); self.assertEqual(before,(root/"bootstrap-manifest.json").read_text())
    def test_apply_payload_enrolls_actor_and_resets_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.fixture(root)
            result=initializer.transform(root,"owner/project","trunk",1234)
            policy=json.loads(result[str(root/".github/agent-policy.json")])
            manifest=json.loads(result[str(root/"bootstrap-manifest.json")])
            self.assertEqual(policy["trusted_actor_ids"],[1234])
            self.assertEqual(manifest["identity"]["trusted_actor_ids"],[1234])
            self.assertEqual(manifest["verification"]["state"],"NOT_VERIFIED")
            self.assertEqual(manifest["verification"]["evidence"],{})
            self.assertTrue(manifest["unrelated"]["preserve"])
    def test_rejects_source_template_and_invalid_actor(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.fixture(root)
            with self.assertRaises(ValueError): initializer.transform(root,initializer.SOURCE,"main",1234)
            with self.assertRaises(ValueError): initializer.transform(root,"owner/project","main",0)

if __name__=="__main__": unittest.main()
