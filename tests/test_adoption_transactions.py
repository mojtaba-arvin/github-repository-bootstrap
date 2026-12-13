from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

import adoption
import adoption_apply
import adoption_migrate
from adoption import AGENTS_GUIDANCE


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class AdoptionPreviewIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.repository = "example/legacy-project"
        self.source_repository = "mojtaba-arvin/github-repository-bootstrap"
        self.source_sha = "a" * 40
        self.base_sha = "b" * 40
        self.path = ".agents/skills/demo/SKILL.md"
        self.skill = b"---\nname: demo\n---\n"
        self.source_manifest = {
            "schema_version": 2,
            "repository": self.source_repository,
            "desired_state": {
                "managed_paths": {
                    self.path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.path,
                        "sha256": digest(self.skill),
                    },
                    ".github/workflows/initialize-template.yml": {
                        "owner": "bootstrap-managed",
                        "source_path": ".github/workflows/initialize-template.yml",
                        "sha256": "c" * 64,
                    },
                }
            },
        }
        self.payloads = {
            "bootstrap-manifest.json": json.dumps(self.source_manifest).encode(),
            "bootstrap-manifest.schema.json": b"{}",
            "component-compatibility.json": b"{}",
            "component-compatibility.schema.json": b"{}",
            self.path: self.skill,
        }
        self.source_tree = {
            key: {"path": key, "mode": "100644"}
            for key in self.payloads
        }
        self.target = {
            "isArchived": False,
            "isDisabled": False,
            "defaultBranchRef": {"name": "main", "target": {"oid": self.base_sha}},
        }

    def test_apply_source_bundle_uses_explicit_source_default_branch(self):
        selected = {
            "desired_state": {
                "managed_paths": {
                    self.path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.path,
                        "sha256": digest(self.skill),
                    }
                }
            }
        }
        payloads = {
            "bootstrap-manifest.json": json.dumps(self.source_manifest).encode(),
            "bootstrap-manifest.schema.json": b"{}",
            "component-compatibility.json": b"{}",
            "component-compatibility.schema.json": b"{}",
            self.path: self.skill,
        }
        entries = {path: {"path": path, "mode": "100644"} for path in payloads}
        with (
            patch("adoption_apply.repository_snapshot", return_value={"defaultBranchRef": {"name": "main"}}),
            patch("adoption_apply.verify_source_checkout") as verify,
            patch("adoption_apply.resolve_commit"),
            patch("adoption_apply.local_source_tree_map", return_value=("tree", entries)),
            patch(
                "adoption_apply.decode_local_source_blob",
                side_effect=lambda root, entry, cache: payloads[entry["path"]],
            ),
            patch("adoption_apply.validate_contract"),
            patch("adoption_apply.select_adoption_manifest", return_value=selected),
        ):
            bundle = adoption_apply.source_bundle(
                self.source_repository, self.source_sha, ROOT, "standard-agent"
            )
        verify.assert_called_once_with(ROOT, self.source_repository, self.source_sha, "main")
        self.assertEqual(bundle[5][self.path], self.skill)
        self.assertEqual(bundle[6][self.path], "100644")

    def run_preview(self, destination_tree, package_report=None):
        with (
            patch("source_checkout.verify_source_checkout") as verify,
            patch("repository_access.resolve_commit"),
            patch("source_checkout.local_source_tree_map", return_value=("d" * 40, self.source_tree)),
            patch(
                "source_checkout.decode_local_source_blob",
                side_effect=lambda root, entry, cache: self.payloads[entry["path"]],
            ),
            patch("template_update.validate_contract"),
            patch("adoption.load_package_contract", return_value=({}, {self.path})),
            patch("adoption.validate_adoption_package", return_value=package_report or {"status": "READY", "diagnostics": []}),
            patch("repository_access.repository_snapshot", return_value=self.target),
            patch("repository_access.tree_map", return_value=("e" * 40, destination_tree)) as read_tree,
            patch("repository_access.decode_blob") as decode,
        ):
            result = adoption.inspect_adoption(
                self.repository, self.source_repository, self.source_sha, ROOT
            )
        return result, verify, read_tree, decode

    def test_preview_is_bounded_read_only_and_excludes_template_initialization_paths(self):
        result, verify, read_tree, decode = self.run_preview({})
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["summary"]["create"], 1)
        self.assertEqual(result["agents_integration"]["action"], "create")
        self.assertEqual(result["inspected_managed_paths"], 1)
        self.assertIn(".github/workflows/initialize-template.yml", result["excluded_template_initialization_paths"])
        verify.assert_called_once_with(ROOT, self.source_repository, self.source_sha, "main")
        requested = read_tree.call_args.args[2]
        self.assertEqual(requested, {self.path, "bootstrap-manifest.json", "AGENTS.md"})
        decode.assert_not_called()

    def test_preview_blocks_file_or_symlink_ancestor_collisions(self):
        result, _, _, _ = self.run_preview({
            ".agents": {"path": ".agents", "type": "blob", "mode": "120000"}
        })
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any(
            item["reason"] == "DESTINATION_PARENT_NOT_DIRECTORY"
            for item in result["conflicts"]
        ))

    def test_preview_blocks_missing_package_dependency_before_ready(self):
        report = {
            "status": "BLOCKED",
            "diagnostics": [{
                "code": "PACKAGE_FILE_MISSING",
                "package": "demo-package",
                "source": self.path,
                "target": "docs/required.md",
                "message": "required dependency missing",
            }],
        }
        result, _, _, _ = self.run_preview({}, report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["package_integrity_validation"], report)
        self.assertTrue(any(item["reason"] == "PACKAGE_FILE_MISSING" for item in result["conflicts"]))

    def test_preview_routes_older_gateway_v2_manifest_to_composite_template_update(self):
        source_manifest = {
            "schema_version": 2,
            "repository": self.source_repository,
            "desired_state": {
                "components": {"github-agent-gateway": {"version": "0.1.0-dev.16"}},
                "managed_paths": {},
            },
        }
        payloads = dict(self.payloads)
        payloads["bootstrap-manifest.json"] = json.dumps(source_manifest).encode()
        source_tree = dict(self.source_tree)
        existing = {
            "schema_version": 2,
            "repository": self.repository,
            "desired_state": {
                "components": {"github-agent-gateway": {"version": "0.1.0-dev.7"}},
                "managed_paths": {},
            },
        }
        tree = {
            "bootstrap-manifest.json": {
                "path": "bootstrap-manifest.json", "type": "blob", "mode": "100644"
            }
        }
        child_result = {"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY"}
        with (
            patch("source_checkout.verify_source_checkout"),
            patch("repository_access.resolve_commit"),
            patch("source_checkout.local_source_tree_map", return_value=("d" * 40, source_tree)),
            patch(
                "source_checkout.decode_local_source_blob",
                side_effect=lambda root, entry, cache: payloads[entry["path"]],
            ),
            patch("template_update.validate_contract") as validate,
            patch("adoption.select_adoption_manifest", return_value=source_manifest),
            patch("adoption.load_package_contract", return_value=({}, set())),
            patch("repository_access.repository_snapshot", return_value=self.target),
            patch("repository_access.tree_map", return_value=("e" * 40, tree)),
            patch("repository_access.decode_blob", return_value=json.dumps(existing).encode()),
            patch(
                "template_update.create_update_pr",
                return_value={"status": "READY", "plan_mode": "TEMPLATE_UPDATE", "plan_id": "f" * 64},
            ) as update_preview,
        ):
            result = adoption.inspect_adoption(
                self.repository, self.source_repository, self.source_sha, ROOT,
                gateway_child_result=child_result,
            )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["plan_mode"], "TEMPLATE_UPDATE")
        update_preview.assert_called_once_with(
            self.repository, self.source_repository, self.source_sha, ROOT,
            preview_only=True, gateway_child_result=child_result,
        )
        self.assertTrue(any(
            call.kwargs.get("check_component_compatibility") is False
            for call in validate.call_args_list
        ))

    def test_preview_routes_a_valid_v2_manifest_to_existing_sync(self):
        existing = {
            "schema_version": 2,
            "repository": self.repository,
            "desired_state": {"managed_paths": {}},
        }
        tree = {
            "bootstrap-manifest.json": {
                "path": "bootstrap-manifest.json", "type": "blob", "mode": "100644"
            }
        }
        with (
            patch("source_checkout.verify_source_checkout"),
            patch("repository_access.resolve_commit"),
            patch("source_checkout.local_source_tree_map", return_value=("d" * 40, self.source_tree)),
            patch(
                "source_checkout.decode_local_source_blob",
                side_effect=lambda root, entry, cache: self.payloads[entry["path"]],
            ),
            patch("template_update.validate_contract"),
            patch("repository_access.repository_snapshot", return_value=self.target),
            patch("repository_access.tree_map", return_value=("e" * 40, tree)),
            patch("repository_access.decode_blob", return_value=json.dumps(existing).encode()),
        ):
            result = adoption.inspect_adoption(
                self.repository, self.source_repository, self.source_sha, ROOT
            )
        self.assertEqual(result["status"], "ALREADY_ADOPTED")
        self.assertIn("template-update", result["next_action"])


class AdoptionApplyTransactionTests(unittest.TestCase):
    def setUp(self):
        self.repository = "example/legacy-project"
        self.source_repository = "mojtaba-arvin/github-repository-bootstrap"
        self.source_sha = "a" * 40
        self.base_sha = "b" * 40
        self.head_sha = "f" * 40
        self.skill_path = ".agents/skills/demo/SKILL.md"
        self.skill = b"demo skill\n"
        self.agents = (AGENTS_GUIDANCE + "\n\n<type>(<scope>): <short, clear description>\n").encode()
        self.include_process_label = True
        self.destination_docs = {
            "AGENTS.md": b"# Destination instructions\\n\\n<type>(<scope>): <short, clear description>\\n",
            "CONTRIBUTING.md": b"DCO sign-off is recommended; do not fabricate a sign-off.\\n",
            "COMMIT_IDENTITY.md": b"Use Git author `Mojtaba Arvin <m.arvin@live.com>` only after confirming this exact email is verified on the maintainer GitHub account.\\nThe GitHub-resolved author is `mojtaba-arvin`.\\n<!-- maintainer-directed-ai-work -->\\nDisclose maintainer-directed AI assistance in the PR description.\\n",
        }
        self.manifest = {"schema_version": 2, "repository": self.repository}
        self.manifest_bytes = (json.dumps(self.manifest, indent=2, ensure_ascii=False) + "\n").encode()
        self.expected = {
            self.skill_path: self.skill,
            "AGENTS.md": self.agents,
            "bootstrap-manifest.json": self.manifest_bytes,
        }
        self.verified_tree = {
            path: {"path": path, "type": "blob", "mode": "100644"}
            for path in self.expected
        }
        self.target = {
            "id": "R_legacy",
            "isArchived": False,
            "isDisabled": False,
            "defaultBranchRef": {"name": "main", "target": {"oid": self.base_sha}},
        }
        self.preview = {
            "status": "READY",
            "default_branch": "main",
            "destination_base_sha": self.base_sha,
            "plan_id": "a" * 64,
        }
        self.source_manifest = {
            "schema_version": 2,
            "repository": self.source_repository,
            "desired_state": {
                "managed_paths": {
                    self.skill_path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.skill_path,
                        "sha256": digest(self.skill),
                    }
                }
            },
        }
        self.plan = {
            "status": "READY",
            "operations": [{
                "path": self.skill_path,
                "source_path": self.skill_path,
                "mode": "100644",
                "sha256": digest(self.skill),
            }],
            "conflicts": [],
            "summary": {"create": 1, "adopt_identical": 0, "preserved": 0, "conflicts": 0},
        }

    def patch_apply(self, *, stale=False, existing=False):
        patches = [
            patch("adoption.inspect_adoption", return_value=self.preview),
            patch("adoption_apply.source_bundle", return_value=(
                self.source_manifest, self.source_manifest, {}, {}, {},
                {self.skill_path: self.skill}, {self.skill_path: "100644"},
            )),
            patch("adoption_apply.repository_snapshot", return_value=self.target),
            patch("adoption_apply.tree_map", side_effect=[
                ("e" * 40, {path: {"path": path, "type": "blob", "mode": "100644"} for path in self.destination_docs}),
                ("e" * 40, self.verified_tree),
            ]),
            patch("adoption_apply.plan_adoption", return_value=self.plan),
            patch("adoption_apply.finalize_preview", side_effect=lambda plan: {**plan, "plan_id": self.preview["plan_id"]}),
            patch("adoption_apply.plan_agents_guidance", return_value={
                "status": "READY", "action": "create", "content": self.agents
            }),
            patch("adoption_apply.build_adopted_manifest", return_value=self.manifest),
            patch("adoption_apply.destination_head_is_current", return_value=not stale),
            patch("adoption_apply.graphql_open_issues", return_value=([{"number": 321}] if existing else [])),
            patch("adoption_apply.graphql_open_pulls", return_value=([{
                "headRefName": "feat/issue-321-bootstrap-adoption-aaaaaaaaaaaa",
                "headRefOid": self.head_sha,
                "baseRefName": "main",
                "body": "Closes #321",
                "number": 654,
            }] if existing else [])),
            patch("adoption_apply.graphql_ref", side_effect=self.ref_side_effect(existing=existing)),
            patch("adoption_apply.graphql_commit", side_effect=lambda repo, sha: (
                {"parents": {"nodes": [{"oid": self.base_sha}]}}
                if existing and sha == self.head_sha else {"tree": {"oid": "c" * 40}}
            )),
            patch("adoption_apply.graphql", side_effect=self.graphql_side_effect()),
            patch("adoption_apply.api", side_effect=self.api_side_effect()),
            patch("adoption_apply.graphql_pull", return_value={
                "number": 654, "url": "https://github.com/example/legacy-project/pull/654",
                "headRefOid": self.head_sha, "baseRefName": "main",
            }),
            patch("adoption_apply.decode_blob", side_effect=lambda repo, entry, cache: self.expected[entry["path"]] if entry["path"] in self.expected else self.destination_docs[entry["path"]]),
            patch("adoption_apply.load_package_contract", return_value=({}, {self.skill_path})),
            patch("adoption_apply.validate_adoption_package", return_value={"status": "READY", "diagnostics": []}),
        ]
        return patches

    def ref_side_effect(self, existing=False):
        def call(repository, ref):
            if ref == "refs/heads/main":
                return {"target": {"oid": self.base_sha}}
            if existing and ref == "refs/heads/feat/issue-321-bootstrap-adoption-aaaaaaaaaaaa":
                return {"target": {"oid": self.head_sha}}
            return None
        return call

    def graphql_side_effect(self):
        def call(query, variables):
            if "labels(first:100)" in query:
                nodes = [{"id": "process-label-id", "name": "kind:process"}] if self.include_process_label else []
                return {"repository": {"labels": {"nodes": nodes}}}
            if "history(first:100" in query:
                actor = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "user": {"login": "mojtaba-arvin"}}
                return {"repository": {"defaultBranchRef": {"target": {"history": {"nodes": [{
                    "oid": "f" * 40, "author": actor, "committer": actor,
                }]}}}}}
            if "author{name email user{login}}" in query:
                actor = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "user": {"login": "mojtaba-arvin"}}
                return {"repository": {"object": {"author": actor, "committer": actor}}}
            if "createIssue" in query:
                return {"createIssue": {"issue": {"number": 321, "url": "https://github.com/example/legacy-project/issues/321"}}}
            if "createPullRequest" in query:
                return {"createPullRequest": {"pullRequest": {
                    "number": 654,
                    "url": "https://github.com/example/legacy-project/pull/654",
                    "headRefOid": self.head_sha,
                    "baseRefName": "main",
                }}}
            raise AssertionError("unexpected GraphQL mutation")
        return call

    def api_side_effect(self):
        def call(method, endpoint, payload):
            if endpoint.endswith("/git/blobs"):
                return {"sha": "d" * 40}
            if endpoint.endswith("/git/trees"):
                return {"sha": "e" * 40}
            if endpoint.endswith("/git/commits"):
                return {"sha": self.head_sha}
            if endpoint.endswith("/git/refs"):
                return {}
            raise AssertionError(f"unexpected GitHub API write: {endpoint}")
        return call

    def test_apply_routes_existing_adopter_to_digest_bound_template_update(self):
        preview = {
            "status": "READY",
            "plan_mode": "TEMPLATE_UPDATE",
            "plan_id": "a" * 64,
            "destination_base_sha": self.base_sha,
        }
        child_result = {"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY"}
        expected = {"status": "PULL_REQUEST_CREATED", "head_sha": self.head_sha}
        with (
            patch("adoption.inspect_adoption", return_value=preview),
            patch("template_update.create_update_pr", return_value=expected) as update_apply,
        ):
            result = adoption_apply.create_adoption_pr(
                self.repository,
                self.source_repository,
                self.source_sha,
                ROOT,
                expected_plan_id="a" * 64,
                gateway_child_result=child_result,
            )
        self.assertEqual(result, expected)
        update_apply.assert_called_once_with(
            self.repository,
            self.source_repository,
            self.source_sha,
            ROOT,
            expected_plan_digest="a" * 64,
            expected_destination_base_sha=self.base_sha,
            gateway_child_result=child_result,
            commit_identity=None,
        )

    def test_apply_package_integrity_failure_stops_before_issue_or_git_writes(self):
        patches = self.patch_apply()
        patches[18] = patch("adoption_apply.validate_adoption_package", return_value={
            "status": "BLOCKED",
            "diagnostics": [{
                "code": "PACKAGE_FILE_MISSING",
                "package": "demo-package",
                "source": self.skill_path,
                "target": "docs/required.md",
                "message": "required dependency missing",
            }],
        })
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT,
                expected_plan_id="a" * 64,
            )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        graphql_mock.assert_not_called()
        api_mock.assert_not_called()

    def test_apply_creates_issue_linked_pr_and_verifies_exact_contents(self):
        patches = self.patch_apply()
        with patches[0], patches[1], patches[2], patches[3] as tree_map_mock, patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT,
                expected_plan_id="a" * 64,
                commit_identity={"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"},
            )
        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        self.assertEqual(result["head_sha"], self.head_sha)
        self.assertEqual(set(result["verified_paths"]), set(self.expected))
        self.assertEqual(tree_map_mock.call_count, 2)
        self.assertEqual(api_mock.call_count, 6)
        mutations = [call.args[0] for call in graphql_mock.call_args_list]
        history_queries = [query for query in mutations if "history(first:100" in query]
        self.assertEqual(len(history_queries), 1)
        self.assertNotIn("orderBy", history_queries[0])
        self.assertIn("author{name email user{login}}", history_queries[0])
        self.assertIn("committer{name email user{login}}", history_queries[0])
        self.assertTrue(any("createIssue" in query for query in mutations))
        self.assertTrue(any("createPullRequest" in query for query in mutations))
        self.assertTrue(all("/git/" in call.args[1] for call in api_mock.call_args_list))
        commit_call = next(call for call in api_mock.call_args_list if call.args[1].endswith("/git/commits"))
        self.assertEqual(commit_call.args[2]["author"], {"name": "Mojtaba Arvin", "email": "m.arvin@live.com"})
        self.assertEqual(commit_call.args[2]["committer"], {"name": "Mojtaba Arvin", "email": "m.arvin@live.com"})
        pr_call = next(call for call in graphql_mock.call_args_list if "createPullRequest" in call.args[0])
        self.assertIn("Process issue: #321", pr_call.args[1]["input"]["body"])
        self.assertIn("<!-- maintainer-directed-ai-work -->", pr_call.args[1]["input"]["body"])
        self.assertIn("AI assistance:", pr_call.args[1]["input"]["body"])
        self.assertNotIn("Signed-off-by:", commit_call.args[2]["message"])
        issue_call = next(call for call in graphql_mock.call_args_list if "createIssue" in call.args[0])
        self.assertEqual(issue_call.args[1]["input"]["labelIds"], ["process-label-id"])
        self.assertEqual(issue_call.args[1]["input"]["title"], "chore(bootstrap): adopt shared repository baseline")
        self.assertIn("## Goal", issue_call.args[1]["input"]["body"])
        self.assertIn("## Acceptance", issue_call.args[1]["input"]["body"])

    def test_stale_destination_stops_before_issue_branch_or_pr_writes(self):
        patches = self.patch_apply(stale=True)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT, expected_plan_id="a" * 64,
                commit_identity={"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"},
            )
        self.assertEqual(result["status"], "STALE_DESTINATION")
        self.assertFalse(any("createIssue" in call.args[0] or "createPullRequest" in call.args[0] for call in graphql_mock.call_args_list))
        api_mock.assert_not_called()


    def test_interrupted_branch_without_pr_is_reused_and_pr_created(self):
        patches = self.patch_apply(existing=True)
        patches[3] = patch("adoption_apply.tree_map", side_effect=[
            ("e" * 40, {path: {"path": path, "type": "blob", "mode": "100644"} for path in self.destination_docs}),
            ("e" * 40, self.verified_tree),
            ("e" * 40, self.verified_tree),
        ])
        patches[10] = patch("adoption_apply.graphql_open_pulls", return_value=[])
        with patches[0], patches[1], patches[2], patches[3] as tree_map_mock, patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT, expected_plan_id="a" * 64,
                commit_identity={"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"},
            )
        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        self.assertEqual(tree_map_mock.call_count, 3)
        api_mock.assert_not_called()
        mutations = [call.args[0] for call in graphql_mock.call_args_list]
        self.assertEqual(sum("createPullRequest" in query for query in mutations), 1)
        self.assertFalse(any("createIssue" in query for query in mutations))

    def test_exact_existing_branch_and_pr_are_reused_without_writes(self):
        patches = self.patch_apply(existing=True)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13], patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT, expected_plan_id="a" * 64,
                commit_identity={"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"},
            )
        self.assertEqual(result["status"], "EXISTING_PR")
        api_mock.assert_not_called()


    def test_apply_continues_without_a_taxonomy_compatible_label(self):
        self.include_process_label = False
        patches = self.patch_apply()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT,
                expected_plan_id="a" * 64,
                commit_identity={"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"},
            )
        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        issue_call = next(call for call in graphql_mock.call_args_list if "createIssue" in call.args[0])
        self.assertNotIn("labelIds", issue_call.args[1]["input"])

    def test_missing_actor_identity_blocks_before_any_mutation(self):
        patches = self.patch_apply()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11], patches[12], patches[13] as graphql_mock, patches[14] as api_mock, patches[15], patches[16], patches[17], patches[18]:
            result = adoption_apply.create_adoption_pr(
                self.repository, self.source_repository, self.source_sha, ROOT,
                expected_plan_id="a" * 64,
            )
        self.assertEqual(result["status"], "BLOCKED_DESTINATION_PREFLIGHT")
        self.assertTrue(result["no_writes"])
        self.assertFalse(any("createIssue" in call.args[0] or "createPullRequest" in call.args[0] for call in graphql_mock.call_args_list))
        api_mock.assert_not_called()


class ManifestMigrationTransactionTests(unittest.TestCase):
    def test_manifest_migration_creates_manifest_only_pr_and_verifies_readback(self):
        repository = "example/legacy-project"
        source_repository = "mojtaba-arvin/github-repository-bootstrap"
        source_sha = "a" * 40
        base_sha = "b" * 40
        head_sha = "f" * 40
        content = b'{"schema_version":2}\n'
        target = {
            "id": "R_legacy",
            "defaultBranchRef": {"name": "main", "target": {"oid": base_sha}},
        }
        verified_tree = {
            "bootstrap-manifest.json": {
                "path": "bootstrap-manifest.json", "type": "blob", "mode": "100644"
            }
        }

        def ref_side_effect(repo, ref):
            if ref == "refs/heads/main":
                return {"target": {"oid": base_sha}}
            return None

        def graphql_side_effect(query, variables):
            if "createIssue" in query:
                return {"createIssue": {"issue": {"number": 411}}}
            if "createPullRequest" in query:
                return {"createPullRequest": {"pullRequest": {
                    "number": 412, "url": "https://github.com/example/legacy-project/pull/412",
                    "headRefOid": head_sha, "baseRefName": "main",
                }}}
            raise AssertionError("unexpected GraphQL mutation")

        def api_side_effect(method, endpoint, payload):
            if endpoint.endswith("/git/blobs"):
                return {"sha": "d" * 40}
            if endpoint.endswith("/git/trees"):
                return {"sha": "e" * 40}
            if endpoint.endswith("/git/commits"):
                return {"sha": head_sha}
            if endpoint.endswith("/git/refs"):
                return {}
            raise AssertionError(f"unexpected GitHub API write: {endpoint}")

        with (
            patch("adoption_migrate.prepare_manifest_migration", return_value={
                "status": "READY", "manifest_bytes": content, "manifest_mode": "100644",
                "destination_base_sha": base_sha, "default_branch": "main",
            }),
            patch("adoption_migrate.repository_snapshot", return_value=target),
            patch("adoption_migrate.graphql_ref", side_effect=ref_side_effect),
            patch("adoption_migrate.destination_head_is_current", return_value=True),
            patch("adoption_migrate.graphql_open_issues", return_value=[]),
            patch("adoption_migrate.graphql", side_effect=graphql_side_effect) as graphql_mock,
            patch("adoption_migrate.graphql_commit", return_value={"tree": {"oid": "c" * 40}}),
            patch("adoption_migrate.api", side_effect=api_side_effect) as api_mock,
            patch("adoption_migrate.tree_map", return_value=("e" * 40, verified_tree)),
            patch("adoption_migrate.decode_blob", return_value=content),
            patch("adoption_migrate.graphql_pull", return_value={
                "number": 412, "url": "https://github.com/example/legacy-project/pull/412",
                "headRefOid": head_sha, "baseRefName": "main",
            }),
        ):
            result = adoption_migrate.create_manifest_migration_pr(
                repository, source_repository, source_sha, ROOT
            )

        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        self.assertEqual(result["verified_paths"], ["bootstrap-manifest.json"])
        self.assertEqual(api_mock.call_count, 4)
        self.assertTrue(any("createPullRequest" in call.args[0] for call in graphql_mock.call_args_list))


if __name__ == "__main__":
    unittest.main()
