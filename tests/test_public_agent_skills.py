from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / ".agents" / "skills"
CATALOG_PATH = SKILLS_DIR / "README.md"
CATALOG = CATALOG_PATH.read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))

SHARED = {
    "github-operation-routing",
    "engineering-standards",
    "engineering-evidence",
}
SPECIALISTS = {
    "issue-creation-decision",
    "dataset-readiness",
    "data-enablement",
    "cli-data-efficiency",
    "prebuilt-image-external-acceptance",
    "actions-policy-blocker-remediation",
    "commit-message-audit",
    "branch-policy-implementation",
    "branch-naming",
    "branch-lifecycle",
    "repository-engineering-governance",
    "bootstrap-adoption",
    "issue-naming",
    "fast-code-review",
    "ci-optimization",
    "versioning-and-release-engineering",
    "project-execution-specification",
}

def skill_dirs() -> dict[str, Path]:
    return {
        p.name: p for p in SKILLS_DIR.iterdir()
        if p.is_dir() and (p / "SKILL.md").is_file()
    }

def relative_links(path: Path, content: str) -> list[Path]:
    links = []
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", content):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = target.split("#", 1)[0]
        if target:
            links.append((path.parent / target).resolve())
    return links

class PublicAgentSkillTests(unittest.TestCase):
    def test_catalog_lists_every_canonical_skill_once(self):
        actual = skill_dirs()
        expected = SHARED | SPECIALISTS
        self.assertEqual(set(actual), expected)
        for name in expected:
            with self.subTest(skill=name):
                self.assertEqual(CATALOG.count(f"]({name}/SKILL.md)"), 1)

    def test_skill_metadata_and_directory_names_are_valid(self):
        for name, directory in skill_dirs().items():
            content = (directory / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertRegex(content, r"(?m)^---$")
                self.assertRegex(content, rf"(?m)^name: {re.escape(name)}$")
                match = re.search(r"(?m)^description: (.+)$", content)
                self.assertIsNotNone(match)
                self.assertGreater(len(match.group(1)), 40)
                self.assertLessEqual(len(match.group(1)), 1024)
                self.assertIn("## Consumer customization", content)
                self.assertIn(f"agent-customizations/skills/{name}.md", content)
                self.assertTrue(content.endswith("\n"))

    def test_specialists_define_trigger_and_non_trigger(self):
        for name in SPECIALISTS:
            content = (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertIn("Trigger", content)
                self.assertRegex(content, r"(?i)do not (?:invoke|use|load)")
                self.assertGreaterEqual(len(re.findall(r"(?m)^## ", content)), 3)

    def test_all_relative_skill_and_reference_links_resolve(self):
        for skill, directory in skill_dirs().items():
            for path in directory.rglob("*.md"):
                content = path.read_text(encoding="utf-8")
                for target in relative_links(path, content):
                    with self.subTest(skill=skill, source=str(path.relative_to(ROOT)), target=str(target)):
                        self.assertTrue(target.is_file(), f"broken relative link: {target}")

    def test_catalog_and_agent_guidance_point_to_canonical_native_path(self):
        self.assertIn(".agents/skills/README.md", AGENTS)
        self.assertIn(".agents/skills/README.md", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("Codex", CATALOG)
        self.assertIn("host compatibility", CATALOG.lower())

    def test_routing_is_not_a_universal_skill_load(self):
        self.assertIn("Do not load the full GitHub Operation Routing Skill before every routine action.", AGENTS)
        for name in SPECIALISTS:
            content = (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertNotIn("Before any GitHub action, load", content)
        routing = (SKILLS_DIR / "github-operation-routing" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("routine supported", routing.lower())

    def test_bootstrap_adoption_requires_pinned_gateway_child_and_single_pr(self):
        skill = (SKILLS_DIR / "bootstrap-adoption" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("BOOTSTRAP_CHILD", skill)
        self.assertIn("agent-gateway-skill.json", skill)
        self.assertIn("full immutable `gateway_ref`", skill)
        self.assertIn("must not create its own Issue, branch, commit, PR", skill)
        self.assertIn("one composite canonical plan document", skill)
        self.assertIn("trusted actors empty", skill)

    def test_repository_governance_modes_have_one_entry_point(self):
        self.assertTrue((SKILLS_DIR / "repository-engineering-governance" / "SKILL.md").is_file())
        self.assertTrue((SKILLS_DIR / "repository-engineering-governance" / "references" / "baseline-adoption.md").is_file())
        self.assertTrue((SKILLS_DIR / "repository-engineering-governance" / "references" / "governance-repair.md").is_file())
        self.assertFalse((SKILLS_DIR / "repository-governance-repair").exists())
        self.assertFalse((SKILLS_DIR / "apply-engineering-standards").exists())

    def test_large_skills_use_phase_loaded_references(self):
        expected = {
            "issue-creation-decision": ["decision-model.md", "issue-authoring.md", "backlog-reconciliation.md"],
            "data-enablement": ["new-repository-onboarding.md", "domain-adaptation.md"],
            "prebuilt-image-external-acceptance": ["e-002-case-study.md", "registry-blob-diagnostics.md", "image-transfer-optimization.md"],
            "commit-message-audit": ["conventional-commit-baseline.md", "ci-enforcement-contract.md"],
            "ci-optimization": ["learning-log.md", "scenario-matrix.md", "actionlint-concurrency-queue.md", "layer-1-performance-engineering.md", "language-build-adapters.md", "cache-security-and-correctness.md"],
        }
        for skill, files in expected.items():
            for name in files:
                with self.subTest(skill=skill, reference=name):
                    self.assertTrue((SKILLS_DIR / skill / "references" / name).is_file())

    def test_every_skill_package_file_is_digest_locked(self):
        managed = MANIFEST["desired_state"]["managed_paths"]
        for directory in skill_dirs().values():
            for path in directory.rglob("*"):
                if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                    continue
                relative = path.relative_to(ROOT).as_posix()
                entry = managed.get(relative)
                with self.subTest(path=relative):
                    self.assertIsNotNone(entry)
                    self.assertEqual(entry["owner"], "bootstrap-managed")
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    self.assertEqual(entry["sha256"], digest)

    def test_manifest_has_no_retired_or_duplicate_skill_sources(self):
        managed = MANIFEST["desired_state"]["managed_paths"]
        paths = [p for p in managed if p.startswith(".agents/skills/")]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertFalse(any(p.startswith("skills/") for p in managed))
        self.assertFalse(any("repository-governance-repair" in p for p in paths))
        self.assertFalse(any("apply-engineering-standards" in p for p in paths))

    def test_host_matrix_documents_native_locations_and_preview_limits(self):
        guide = (ROOT / "docs/architecture/agent-skill-host-compatibility.md").read_text(encoding="utf-8")
        for value in (".agents/skills", ".claude/skills", ".github/skills", "public preview", "2.90.0"):
            with self.subTest(value=value):
                self.assertIn(value, guide)


    def test_gateway_routing_references_use_installed_root_guidance(self):
        for name in (
            "actions-policy-blocker-remediation",
            "branch-policy-implementation",
            "commit-message-audit",
            "issue-creation-decision",
        ):
            content = (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertIn("repository root `AGENTS.md`", content)
                self.assertNotIn("docs/gateway-operation-routing.md", content)

    def test_dataset_readiness_assesses_the_named_dataset(self):
        content = (SKILLS_DIR / "dataset-readiness" / "SKILL.md").read_text(encoding="utf-8").lower()
        for term in ("coverage", "representativeness", "label quality", "intended use", "unknowns"):
            with self.subTest(term=term):
                self.assertIn(term, content)

    def test_mandatory_third_party_acceptance_gates_remain_tracked(self):
        content = (ROOT / "policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md").read_text(encoding="utf-8")
        self.assertIn("mandatory acceptance gate", content)
        self.assertIn("must remain visible as a tracking Issue", content)
        self.assertIn("Close an item as `not_planned` only after confirming", content)

    def test_issue_decision_skill_delegates_normative_rules_to_public_policy(self):
        decision = (SKILLS_DIR / "issue-creation-decision" / "references" / "decision-model.md").read_text(encoding="utf-8")
        policy = (ROOT / "policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md").read_text(encoding="utf-8")
        self.assertIn("policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md", decision)
        self.assertIn("sole normative decision procedure", decision)
        self.assertIn("mandatory acceptance gate", policy)
        self.assertNotIn("CORE_IMPLEMENTATION", decision)
        self.assertLess(len(decision), 4000)

    def test_pending_work_secondary_docs_delegate_to_the_canonical_contract(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        maintenance = (ROOT / "docs/architecture/template-maintenance.md").read_text(encoding="utf-8")
        for content in (readme, maintenance):
            self.assertIn("pending-work-recovery.md", content)
            self.assertNotIn("queue: single", content)
            self.assertNotIn("The workflow is the canonical writer", content)

    def test_versioning_and_release_documents_have_separate_authorities(self):
        skill_dir = SKILLS_DIR / "versioning-and-release-engineering"
        versioning = (skill_dir / "references/versioning-policy.md").read_text(encoding="utf-8")
        release = (skill_dir / "references/release-lifecycle.md").read_text(encoding="utf-8")
        contract_map = (ROOT / "docs/architecture/canonical-contracts.md").read_text(encoding="utf-8")
        self.assertIn("source snapshot", versioning.lower())
        self.assertIn("release lifecycle", versioning.lower())
        self.assertIn("versioning policy", release.lower())
        self.assertNotIn("The GitHub Release `name` must equal its `tag_name` exactly", release)
        self.assertIn("Version semantics and compatibility", contract_map)
        self.assertIn("Release transaction and publication evidence", contract_map)
        package = json.loads((ROOT / "package-integrity.json").read_text(encoding="utf-8"))["packages"][0]
        members = {item["path"] for item in package["members"]}
        dependencies = {item["path"] for item in package["dependencies"]}
        self.assertIn(".agents/skills/versioning-and-release-engineering/references/versioning-policy.md", members)
        self.assertIn(".agents/skills/versioning-and-release-engineering/references/release-lifecycle.md", members)
        self.assertNotIn("docs/versioning-policy.md", dependencies)
        self.assertNotIn("docs/release-lifecycle.md", dependencies)

    def test_issue_authoring_and_adoption_skills_delegate_shared_contracts(self):
        authoring = (SKILLS_DIR / "issue-creation-decision" / "references" / "issue-authoring.md").read_text(encoding="utf-8")
        adoption = (SKILLS_DIR / "bootstrap-adoption" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Issue Lifecycle Policy", authoring)
        self.assertNotIn("Mandatory language gate", authoring)
        self.assertLess(len(authoring), 2200)
        self.assertIn("pending-work-recovery.md", adoption)
        self.assertIn("does not define a second recovery procedure", adoption)
        self.assertNotIn("find the exact repository's open Issue labeled", adoption)

    def test_readme_uses_distinct_adoption_overview_and_procedure_headings(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Adoption overview", readme)
        self.assertIn("## Run an adoption preview", readme)
        self.assertNotIn("## Adopt an existing repository", readme)

    def test_package_integrity_docs_match_the_implemented_contract(self):
        contract = (ROOT / "docs/architecture/package-integrity-contract.md").read_text(encoding="utf-8")
        contract_map = (ROOT / "docs/architecture/canonical-contracts.md").read_text(encoding="utf-8")
        self.assertIn("Accepted and implemented", contract)
        self.assertIn("validate_package_integrity.py", contract)
        self.assertIn("Adoption Preview", contract)
        self.assertIn("Apply re-reads the exact destination base SHA", contract)
        self.assertNotIn("This PR introduces the contract and schema only", contract)
        self.assertIn("Package membership and dependency inventory", contract_map)
        self.assertIn("Package integrity semantics", contract_map)

    def test_external_acceptance_is_one_complete_external_run(self):
        template = (SKILLS_DIR / "prebuilt-image-external-acceptance" / "ACCEPTANCE-PLAN-TEMPLATE.md").read_text(encoding="utf-8")
        skill = (SKILLS_DIR / "prebuilt-image-external-acceptance" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("explicit `PASS` result", template)
        self.assertIn("failed or partial launcher download", skill)
        self.assertIn("isolated `DOCKER_CONFIG`", skill)
        self.assertIn("preservation of a pre-existing host Docker login", skill)
        self.assertIn("newest **complete, published, non-draft, non-prerelease** release", skill)
        self.assertIn("verify SHA-256 before extraction or execution", skill)
        self.assertIn("one complete run", skill)
        self.assertIn("actual measured experiment/cohort", skill)
        self.assertIn("EXTERNAL_HOST_RUN_PASS", skill)
        self.assertIn("EVIDENCE_PUBLICATION_PASS", skill)
        self.assertIn("EXTERNAL_ACCEPTANCE_PASS", skill)
        self.assertNotIn("HOST_PREFLIGHT_PASS", skill)
        self.assertNotIn("MEASURED_COHORT_DISPATCHED", skill)
        self.assertNotIn("preflight installer MUST NOT", skill)
        self.assertIn("Standalone release-bundle execution", template)
        self.assertIn("one tested launcher invocation", template)
        self.assertNotIn("Standalone release-bundle preflight", template)
        self.assertNotIn("Measured cohort dispatch from installer: **forbidden**", template)
        self.assertNotIn("preflight success alone", template)

    def test_governance_guidance_resolves_gateway_from_the_installed_lock(self):
        content = (SKILLS_DIR / "repository-engineering-governance" / "references" / "governance-repair.md").read_text(encoding="utf-8")
        self.assertIn(".github/agent-gateway-skill.json", content)
        self.assertIn("Never use a hard-coded historical SHA", content)

    def test_inspection_listing_consumes_the_full_pipeline(self):
        script = (ROOT / ".github/agent-tasks/inspect.sh").read_text(encoding="utf-8")
        self.assertIn("sort | sed -n '1,200p'", script)
        self.assertNotIn("sort | head -200", script)

    def test_branch_lifecycle_preserves_information_not_branch_objects(self):
        skill = (SKILLS_DIR / "branch-lifecycle" / "SKILL.md").read_text(encoding="utf-8")
        playbook = (SKILLS_DIR / "branch-lifecycle" / "references" / "branch-disposition-playbook.md").read_text(encoding="utf-8")
        for content in (skill, playbook):
            with self.subTest(source="branch-lifecycle"):
                self.assertIn("not branch", content)
                self.assertIn("merely for ceremony", content)
                self.assertIn("Archiving is", content)
                self.assertIn("cannot reasonably be integrated into the default branch or an existing durable record", content)
        self.assertIn("choose `DELETE` directly", skill)
        self.assertIn("use `DELETE` directly", playbook)

    def test_no_private_consumer_dependency_in_public_skills(self):
        for path in SKILLS_DIR.rglob("*.md"):
            content = path.read_text(encoding="utf-8").lower()
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertNotIn("mojtaba-arvin/commands", content)
                self.assertNotIn("private commands repository", content)


    def test_routing_evaluation_fixtures_are_well_formed_and_reference_known_skills(self):
        fixture = json.loads((ROOT / "tests/fixtures/agent-skill-routing.json").read_text(encoding="utf-8"))
        self.assertEqual(fixture["schema_version"], 1)
        self.assertIn("not proof of actual model selection", fixture["purpose"])
        known = set(skill_dirs())
        ids = [case["id"] for case in fixture["cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        for case in fixture["cases"]:
            with self.subTest(case=case["id"]):
                self.assertIn(case["kind"], {"positive", "negative", "ambiguous", "composition"})
                self.assertTrue(case["prompt"].strip())
                self.assertTrue(set(case["expected_skills"]).issubset(known))
                if case["kind"] == "negative":
                    self.assertEqual(case["expected_skills"], [])
                    self.assertEqual(case["expected_action"], "no-skill")
                if case["kind"] == "ambiguous":
                    self.assertEqual(case["expected_skills"], [])
                    self.assertEqual(case["expected_action"], "inspect-or-ask")
                if case["kind"] == "composition":
                    self.assertGreaterEqual(len(case["expected_skills"]), 2)
                    self.assertEqual(case["expected_action"], "compose")
        kinds = {case["kind"] for case in fixture["cases"]}
        self.assertEqual(kinds, {"positive", "negative", "ambiguous", "composition"})


    def test_consumer_distributed_entrypoints_link_to_immutable_bootstrap_docs(self):
        readme = (ROOT / ".agents/skills/README.md").read_text(encoding="utf-8")
        adoption = (ROOT / ".agents/skills/bootstrap-adoption/SKILL.md").read_text(encoding="utf-8")
        expected = (
            "https://github.com/mojtaba-arvin/github-repository-bootstrap/blob/v0.1.0-dev.11/docs/architecture/agent-skill-host-compatibility.md",
            "https://github.com/mojtaba-arvin/github-repository-bootstrap/blob/v0.1.0-dev.11/docs/architecture/bootstrap-adoption-architecture.md",
            "https://github.com/mojtaba-arvin/github-repository-bootstrap/blob/v0.1.0-dev.11/docs/architecture/adoption-execution-contract.md",
        )
        for link in expected:
            with self.subTest(link=link):
                self.assertIn(link, readme + adoption)
        self.assertNotIn("../../docs/architecture/agent-skill-host-compatibility.md", readme)
        self.assertNotIn("../../../docs/architecture/bootstrap-adoption-architecture.md", adoption)
        self.assertNotIn("../../../docs/architecture/adoption-execution-contract.md", adoption)

    def test_on_demand_references_are_linked_from_skill_entrypoints(self):
        expected = {
            "issue-creation-decision": ["decision-model.md", "issue-authoring.md", "backlog-reconciliation.md"],
            "data-enablement": ["new-repository-onboarding.md", "domain-adaptation.md"],
            "prebuilt-image-external-acceptance": ["e-002-case-study.md", "registry-blob-diagnostics.md", "image-transfer-optimization.md"],
            "commit-message-audit": ["conventional-commit-baseline.md", "ci-enforcement-contract.md"],
            "repository-engineering-governance": ["baseline-adoption.md", "governance-repair.md"],
        }
        for skill, references in expected.items():
            content = (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")
            for reference in references:
                with self.subTest(skill=skill, reference=reference):
                    self.assertRegex(content, rf"\]\([^)]*{re.escape(reference)}[^)]*\)")



    def test_ci_optimization_skill_covers_safe_selective_validation_and_learning(self):
        skill = (SKILLS_DIR / "ci-optimization" / "SKILL.md").read_text(encoding="utf-8")
        matrix = (SKILLS_DIR / "ci-optimization" / "references" / "scenario-matrix.md").read_text(encoding="utf-8")
        log = (SKILLS_DIR / "ci-optimization" / "references" / "learning-log.md").read_text(encoding="utf-8")
        for phrase in (
            "fail closed", "mixed changes", "required aggregate gate",
            "unknown paths", "exact candidate SHA", "before/after",
            "Consumer customization",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, skill)
        for phrase in ("Docs-only", "Workflow/action/policy/classifier/gate", "Empty diff", "Queue time", "Total runner-minutes"):
            with self.subTest(matrix=phrase):
                self.assertIn(phrase, matrix)
        self.assertIn("GHIF: path-selective PR validation", log)
        self.assertIn("resilient-delivery: path-selective validation and workstation artifact lifecycle", log)
        self.assertIn("Artifact producer/consumer boundaries", skill)
        self.assertIn("Artifact build, publish, and preflight lifecycle", matrix)
        self.assertIn("Latency improvement is therefore not yet quantitatively verified.", log)

    def test_commit_ci_enforcement_detail_is_loaded_on_demand(self):
        skill = (SKILLS_DIR / "commit-message-audit" / "SKILL.md").read_text(encoding="utf-8")
        reference = (SKILLS_DIR / "commit-message-audit" / "references" / "ci-enforcement-contract.md").read_text(encoding="utf-8")
        self.assertIn("CI enforcement contract reference", skill)
        self.assertNotIn("Validate both merge inputs", skill)
        self.assertIn("Validate both merge inputs", reference)

    def test_fast_code_review_uses_three_questions_and_material_comment_threshold(self):
        skill = (SKILLS_DIR / "fast-code-review" / "SKILL.md").read_text(encoding="utf-8")
        headings = [
            line.removeprefix("## ")
            for line in skill.splitlines()
            if line.startswith("## ")
        ]
        self.assertEqual(headings, [
            "Trigger and non-trigger",
            "Mission",
            "1. Is the behavior correct?",
            "2. Is state and data handling safe?",
            "3. Does it create architectural or security risk?",
            "Comment discipline",
            "Review workflow",
            "Decision",
            "Consumer customization",
        ])
        for phrase in (
            "introduced or materially worsened by this PR",
            "trigger and engineering consequence are concrete",
            "important enough to justify spending the author's time",
            "If none of the three questions reveals a material risk, leave no comments",
            "move to the next PR",
            "exact head SHA",
            "A clean review with no comments is a valid result",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, skill)
        for phrase in (
            "Formatting, naming, wording, or style preferences",
            "Speculative edge cases without a credible trigger",
            "Pre-existing issues outside the change",
        ):
            with self.subTest(excluded=phrase):
                self.assertIn(phrase, skill)
    def test_bug_issue_lifecycle_document_is_present_and_evidence_based(self):
        policy = (ROOT / "docs/architecture/bug-issue-lifecycle.md").read_text(encoding="utf-8")
        for term in (
            "CONFIRMED_ACTIONABLE", "UNKNOWN_PRESERVE",
            "A merged PR alone does not prove a Bug is fixed",
            "Age is an alert for triage, never a reason to close",
            "Gateway request, workflow tracker",
        ):
            with self.subTest(term=term):
                self.assertIn(term, policy)


    def test_ci_optimization_adapters_and_performance_contracts_are_actionable(self):
        skill = (SKILLS_DIR / "ci-optimization" / "SKILL.md").read_text(encoding="utf-8")
        layer1 = (SKILLS_DIR / "ci-optimization" / "references/layer-1-performance-engineering.md").read_text(encoding="utf-8")
        adapters = (SKILLS_DIR / "ci-optimization" / "references/language-build-adapters.md").read_text(encoding="utf-8")
        cache = (SKILLS_DIR / "ci-optimization" / "references/cache-security-and-correctness.md").read_text(encoding="utf-8")
        for marker in ("layer-1-performance-engineering.md", "language-build-adapters.md", "cache-security-and-correctness.md"):
            self.assertIn(marker, skill)
        for marker in ("Queue time", "Critical-path", "runner-minutes", "Duration-aware test sharding", "immutable artifact"):
            self.assertIn(marker.lower(), layer1.lower())
        for ecosystem in ("Python", "Go", "TypeScript and JavaScript", "Rust", "Swift and Xcode", "C and C++", "Docker and OCI"):
            with self.subTest(ecosystem=ecosystem):
                self.assertIn(ecosystem, adapters)
        for marker in ("Cache is disposable acceleration", "Trust boundaries", "fork PRs", "cache miss"):
            self.assertIn(marker.lower(), cache.lower())
        self.assertIn("Do not prescribe", skill)
        self.assertIn("Consumer customization", skill)
if __name__ == "__main__":
    unittest.main()
