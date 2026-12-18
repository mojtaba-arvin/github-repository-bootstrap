import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/bootstrap-adoption/SKILL.md"


class BootstrapAdoptionTemplateUpdateSourcePinTests(unittest.TestCase):
    def test_new_preview_uses_primary_gateway_source_not_compatibility_set(self):
        content = SKILL.read_text(encoding="utf-8")
        self.assertIn("Canonical Template Update source selection", content)
        self.assertIn("BOOTSTRAP_TEMPLATE_UPDATE_SOURCE_COMMIT", content)
        self.assertIn("BOOTSTRAP_TEMPLATE_UPDATE_SOURCE_COMMITS", content)
        self.assertIn("compatibility allowlist, not a menu of equally current sources", content)
        self.assertIn("must never be selected for a new Preview", content)
        self.assertIn("previously admitted Preview/Apply pair", content)

    def test_stale_gateway_child_must_be_upgraded_before_bootstrap_preview(self):
        content = SKILL.read_text(encoding="utf-8")
        self.assertIn("canonical Gateway Skill's `UPGRADE` procedure first", content)
        self.assertIn("Re-read both locator and lock after merge", content)
        self.assertIn("Do not expect GH-021 to update Gateway-owned files", content)
        self.assertIn("Never choose an older Bootstrap source to work around", content)


if __name__ == "__main__":
    unittest.main()
