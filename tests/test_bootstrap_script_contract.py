from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "github-repository-bootstrap" / "bootstrap.sh"


class BootstrapScriptPolicyTests(unittest.TestCase):
    def test_apply_uses_manifest_branch_deletion_policy_and_exact_readback(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("def desired_delete_branch_on_merge(manifest):", source)
        self.assertIn('"delete_branch_on_merge": delete_branch_on_merge,', source)
        self.assertIn('final_repo.get("delete_branch_on_merge") is delete_branch_on_merge', source)
        self.assertNotIn('"delete_branch_on_merge": True,', source)
        self.assertNotIn('final_repo.get("delete_branch_on_merge") is True', source)


if __name__ == "__main__":
    unittest.main()
