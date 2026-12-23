"""Tests for Bootstrap's tag-bound source distribution."""

import hashlib
import importlib.util
import json
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "scripts/github-repository-bootstrap/build_distribution.py"
SPEC = importlib.util.spec_from_file_location("bootstrap_build_distribution", BUILDER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load the source distribution builder")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


class SourceDistributionTests(unittest.TestCase):
    def create_repository(self, root: Path, version: str = "1.2.3") -> str:
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Distribution Test"], cwd=root, check=True)
        subprocess.run(
            ["git", "config", "user.email", "distribution-test@example.invalid"],
            cwd=root,
            check=True,
        )
        (root / "VERSION").write_text(version + "\n", encoding="utf-8")
        (root / "README.md").write_text("# source fixture\n", encoding="utf-8")
        manifest = {
            "schema_version": 2,
            "desired_state": {
                "components": {
                    "github-repository-bootstrap": {
                        "repository": "mojtaba-arvin/github-repository-bootstrap",
                        "version": version,
                        "commit": "0000000000000000000000000000000000000000",
                        "contracts": {"manifest_schemas": [2]},
                    }
                }
            },
        }
        (root / "bootstrap-manifest.json").write_text(
            json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8"
        )
        subprocess.run(
            ["git", "add", "VERSION", "README.md", "bootstrap-manifest.json"],
            cwd=root,
            check=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "test: create source fixture"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "tag", "v" + version], cwd=root, check=True)
        source_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        manifest_path = root / "bootstrap-manifest.json"
        fixture = json.loads(manifest_path.read_text(encoding="utf-8"))
        fixture["desired_state"]["components"]["github-repository-bootstrap"]["commit"] = source_commit
        manifest_path.write_text(json.dumps(fixture, sort_keys=True) + "\n", encoding="utf-8")
        subprocess.run(["git", "add", "bootstrap-manifest.json"], cwd=root, check=True)
        subprocess.run(
            ["git", "commit", "-m", "test: bind functional source commit"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "tag", "-f", "v" + version], cwd=root, check=True)
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def test_builds_deterministic_archives_and_verified_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            repository = temp_root / "repository"
            source_commit = self.create_repository(repository)
            first = temp_root / "first"
            second = temp_root / "second"

            manifest = BUILDER.build_distribution(repository, "v1.2.3", first)
            BUILDER.build_distribution(repository, "v1.2.3", second)

            self.assertEqual(manifest["source_commit"], source_commit)
            self.assertEqual(manifest["version"], "1.2.3")
            self.assertEqual(manifest["tag"], "v1.2.3")
            self.assertEqual(
                sorted(path.name for path in first.iterdir()),
                [
                    "SHA256SUMS",
                    "bootstrap-compatibility.json",
                    "github-repository-bootstrap-1.2.3.tar.gz",
                    "github-repository-bootstrap-1.2.3.zip",
                    "release-manifest.json",
                ],
            )
            for name in (
                "github-repository-bootstrap-1.2.3.tar.gz",
                "github-repository-bootstrap-1.2.3.zip",
                "release-manifest.json",
                "SHA256SUMS",
            ):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())

            checksum_lines = (first / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(checksum_lines), 4)
            for line in checksum_lines:
                expected, name = line.split("  ", 1)
                self.assertEqual(hashlib.sha256((first / name).read_bytes()).hexdigest(), expected)

            compatibility = json.loads((first / "bootstrap-compatibility.json").read_text(encoding="utf-8"))
            self.assertEqual(compatibility["descriptor_schema_version"], 1)
            self.assertEqual(compatibility["tag"], "v1.2.3")
            self.assertEqual(compatibility["tag_commit"], source_commit)
            functional_source_commit = subprocess.run(
                ["git", "rev-parse", "HEAD^"],
                cwd=repository,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(compatibility["functional_source_commit"], functional_source_commit)
            self.assertEqual(compatibility["gateway_compatibility"]["status"], "PENDING_GATEWAY")
            self.assertEqual(
                compatibility["gateway_compatibility"]["channel"],
                "existing_consumer_template_update",
            )

            release_manifest = json.loads((first / "release-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(release_manifest["source_commit"], source_commit)
            self.assertEqual(len(release_manifest["artifacts"]), 2)
            with tarfile.open(first / "github-repository-bootstrap-1.2.3.tar.gz", "r:gz") as archive:
                self.assertIn("github-repository-bootstrap-1.2.3/README.md", archive.getnames())
            with zipfile.ZipFile(first / "github-repository-bootstrap-1.2.3.zip") as archive:
                self.assertIn("github-repository-bootstrap-1.2.3/README.md", archive.namelist())

    def test_rejects_version_tag_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repository"
            self.create_repository(root, "1.2.4")
            with self.assertRaisesRegex(BUILDER.DistributionError, "must exactly match VERSION"):
                BUILDER.build_distribution(root, "v1.2.3", Path(temporary) / "dist")

    def test_rejects_tag_that_does_not_point_to_head(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            root = temp_root / "repository"
            self.create_repository(root)
            (root / "README.md").write_text("# changed after tag\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(
                ["git", "commit", "-m", "test: move head after tag"],
                cwd=root,
                check=True,
                capture_output=True,
            )
            with self.assertRaisesRegex(BUILDER.DistributionError, "checkout HEAD"):
                BUILDER.build_distribution(root, "v1.2.3", temp_root / "dist")

    def test_release_distribution_is_repository_owned_and_gateway_published(self) -> None:
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        managed_paths = manifest["desired_state"]["managed_paths"]
        self.assertNotIn(".github/workflows/release-distribution.yml", managed_paths)
        self.assertNotIn(
            "scripts/github-repository-bootstrap/build_distribution.py", managed_paths
        )
        workflow = (ROOT / ".github/workflows/release-distribution.yml").read_text(encoding="utf-8")
        self.assertIn('workflow_dispatch:', workflow)
        self.assertIn('PYTHONDONTWRITEBYTECODE: "1"', workflow)
        self.assertIn('cat "$RUNNER_TEMP/bootstrap-source-distribution/release-manifest.json"', workflow)
        self.assertIn('cat "$RUNNER_TEMP/bootstrap-source-distribution/SHA256SUMS"', workflow)
        self.assertIn("gateway_request_id:", workflow)
        self.assertIn("inputs.gateway_request_id", workflow)
        self.assertIn('tags:\n      - "v*"', workflow)
        self.assertIn("actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", workflow)
        self.assertIn("Gateway GH-008", workflow)
        self.assertNotIn("gh release create", workflow)


if __name__ == "__main__":
    unittest.main()
