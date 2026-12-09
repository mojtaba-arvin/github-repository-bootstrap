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

SHARED = {
    "github-operation-routing": "skills/github-operation-routing/SKILL.md",
    "engineering-standards": "skills/engineering-standards/SKILL.md",
    "engineering-evidence": "skills/engineering-evidence/SKILL.md",
}
SPECIALISTS = {
    "issue-creation-decision": "Backlog & Issue Management",
    "dataset-readiness": "Data Quality & Readiness",
    "data-enablement": "Data Architecture & Product Enablement",
    "cli-data-efficiency": "Developer Tooling & Data Access",
    "prebuilt-image-external-acceptance": "Build, Packaging & External Acceptance",
    "actions-policy-blocker-remediation": "GitHub Actions & CI Governance",
    "commit-message-audit": "Git & Change Governance",
    "branch-policy-implementation": "Git & Change Governance",
    "repository-governance-repair": "Repository Governance & Agent Operability",
    "apply-engineering-standards": "Engineering Quality & Standards",
}
SUPPORT = (
    "skills/data-enablement/ADOPTION-PLAN-TEMPLATE.md",
    "skills/prebuilt-image-external-acceptance/ACCEPTANCE-PLAN-TEMPLATE.md",
    "docs/architecture/data-enablement.md",
    "docs/architecture/skill-customization.md",
    "skills/README.md",
    *SHARED.values(),
    *(f"skills/{name}/SKILL.md" for name in SPECIALISTS),
)

class PublicAgentSkillTests(unittest.TestCase):
    def test_catalog_lists_each_canonical_skill_once(self):
        for name in (*SHARED, *SPECIALISTS):
            with self.subTest(skill=name):
                self.assertEqual(CATALOG.count(f"]({name}/SKILL.md)"), 1)
                self.assertTrue((ROOT / f"skills/{name}/SKILL.md").is_file())

    def test_specialists_have_distinct_categories_and_triggers(self):
        for name, category in SPECIALISTS.items():
            with self.subTest(skill=name):
                content = (ROOT / f"skills/{name}/SKILL.md").read_text(encoding="utf-8")
                self.assertIn(f"**Category:** {category}", content)
                self.assertIn("**Trigger:**", content)
                self.assertIn("**Do not invoke:**", content)

    def test_skill_metadata_and_customization_contract(self):
        all_skills = {**SHARED, **{n: f"skills/{n}/SKILL.md" for n in SPECIALISTS}}
        for name, path in all_skills.items():
            with self.subTest(skill=name):
                content = (ROOT / path).read_text(encoding="utf-8")
                self.assertRegex(content, rf"(?m)^name: {re.escape(name)}$")
                self.assertIn("## Consumer customization", content)
                self.assertTrue(content.endswith("\n"))
        for name, path in SHARED.items():
            content = (ROOT / path).read_text(encoding="utf-8")
            required = "## Acceptance" if name == "github-operation-routing" else ("## Review checklist" if name == "engineering-standards" else "## Output")
            self.assertIn(required, content)

    def test_consumer_customization_uses_one_canonical_contract(self):
        contract = (ROOT / "docs/architecture/skill-customization.md").read_text(encoding="utf-8")
        self.assertIn("composition/decorator pattern", contract)
        for name, path in {**SHARED, **{n: f"skills/{n}/SKILL.md" for n in SPECIALISTS}}.items():
            with self.subTest(skill=name):
                content = (ROOT / path).read_text(encoding="utf-8")
                self.assertIn(f"agent-customizations/skills/{name}.md", content)
                self.assertIn("Consumer Skill Customization Contract", content)
                section = content.split("## Consumer customization", 1)[1]
                self.assertLess(len(section), 700)

    def test_specialist_routing_references_single_canonical_skill(self):
        for name in ("actions-policy-blocker-remediation", "apply-engineering-standards",
                     "branch-policy-implementation", "commit-message-audit",
                     "issue-creation-decision", "repository-governance-repair"):
            with self.subTest(skill=name):
                content = (ROOT / f"skills/{name}/SKILL.md").read_text(encoding="utf-8")
                section = content.split("## Mandatory operation routing", 1)[1].split("\\n## ", 1)[0]
                self.assertIn("github-operation-routing/SKILL.md", section)
                self.assertIn("single source of truth", section)

    def test_no_private_consumer_dependency_in_public_skills(self):
        for path in SUPPORT:
            with self.subTest(path=path):
                content = (ROOT / path).read_text(encoding="utf-8").lower()
                self.assertNotIn("mojtaba-arvin/commands", content)
                self.assertNotIn("private commands repository", content)

    def test_agent_guidance_discovers_skills_and_extensions(self):
        self.assertIn("skills/README.md", AGENTS)
        self.assertIn("Before any GitHub read, write", AGENTS)
        self.assertIn("Load only the Skills relevant", AGENTS)
        self.assertIn("agent-customizations/skills/<skill-id>.md", AGENTS)
        for name in SHARED:
            self.assertIn(f"{name}/SKILL.md", AGENTS)

    def test_catalog_defines_snapshot_pinning_and_conditional_invocation(self):
        self.assertIn("full lowercase 40-character Bootstrap commit SHA", CATALOG)
        self.assertIn("one immutable Bootstrap snapshot", CATALOG)
        self.assertIn("Load only the Skill(s)", CATALOG)

    def test_all_canonical_sources_and_assets_are_bootstrap_managed_and_digest_locked(self):
        managed = MANIFEST["desired_state"]["managed_paths"]
        for path in SUPPORT:
            with self.subTest(path=path):
                entry = managed[path]
                self.assertEqual(entry["owner"], "bootstrap-managed")
                self.assertEqual(entry["source_path"], path)
                expected = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                self.assertEqual(entry["sha256"], expected)

    def test_consumer_customization_is_repository_owned(self):
        entry = MANIFEST["desired_state"]["managed_paths"]["agent-customizations/README.md"]
        self.assertEqual(entry["owner"], "repository-owned")
        self.assertNotIn("sha256", entry)
        doc = (ROOT / "docs/architecture/skill-customization.md").read_text(encoding="utf-8")
        self.assertIn("composition/decorator pattern", doc)
        self.assertIn("may not weaken", doc)
        self.assertIn("template updates", doc.lower())

if __name__ == "__main__":
    unittest.main()
