from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"
CATALOG = (SKILLS_DIR / "README.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))

EXPECTED = {
    "github-operation-routing": "skills/github-operation-routing/SKILL.md",
    "engineering-standards": "skills/engineering-standards/SKILL.md",
    "engineering-evidence": "skills/engineering-evidence/SKILL.md",
}


class PublicAgentSkillTests(unittest.TestCase):
    def test_catalog_lists_each_canonical_skill_once(self):
        for name, path in EXPECTED.items():
            with self.subTest(skill=name):
                self.assertEqual(CATALOG.count(f"]({name}/SKILL.md)"), 1)
                self.assertTrue((ROOT / path).is_file())

    def test_skill_metadata_and_required_sections(self):
        for name, path in EXPECTED.items():
            with self.subTest(skill=name):
                content = (ROOT / path).read_text(encoding="utf-8")
                self.assertRegex(content, rf"(?m)^name: {re.escape(name)}$")
                self.assertIn("## Mission", content)
                required_heading = "## Acceptance" if name == "github-operation-routing" else ("## Review checklist" if name == "engineering-standards" else "## Output")
                self.assertIn(required_heading, content)
                self.assertTrue(content.endswith("\n"))

    def test_shared_skills_have_no_private_consumer_dependency(self):
        for path in EXPECTED.values():
            with self.subTest(path=path):
                content = (ROOT / path).read_text(encoding="utf-8").lower()
                self.assertNotIn("mojtaba-arvin/commands", content)
                self.assertNotIn("private skill", content)
        routing = (ROOT / EXPECTED["github-operation-routing"]).read_text(encoding="utf-8")
        self.assertIn("Prefer lightweight authenticated GraphQL queries", routing)
        self.assertIn("Do not use REST as the default read path", routing)

    def test_agent_guidance_discovers_skills_and_invokes_them_conditionally(self):
        self.assertIn("skills/README.md", AGENTS)
        self.assertIn("Before any GitHub read, write", AGENTS)
        self.assertIn("Load only the Skills relevant", AGENTS)
        self.assertIn("do not load it merely because", CATALOG.lower())
        for name in EXPECTED:
            self.assertIn(f"{name}/SKILL.md", AGENTS)

    def test_catalog_defines_snapshot_pinning_and_conditional_invocation(self):
        self.assertIn("full lowercase 40-character Bootstrap commit SHA", CATALOG)
        self.assertIn("not as independently floating documents", CATALOG)
        self.assertIn("Routing is an action precondition", CATALOG)

    def test_all_skill_sources_are_bootstrap_managed_and_digest_locked(self):
        managed = MANIFEST["desired_state"]["managed_paths"]
        for path in (*EXPECTED.values(), "skills/README.md"):
            with self.subTest(path=path):
                entry = managed[path]
                self.assertEqual(entry["owner"], "bootstrap-managed")
                self.assertEqual(entry["source_path"], path)
                expected = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                self.assertEqual(entry["sha256"], expected)


if __name__ == "__main__":
    unittest.main()
