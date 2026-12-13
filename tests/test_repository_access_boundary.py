from __future__ import annotations
import ast,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FORBIDDEN={"api","graphql","graphql_commit","graphql_ref","graphql_tree_entries","graphql_blob_text","graphql_open_issues","graphql_open_pulls","graphql_pull","graphql_issue","repository_snapshot","decode_blob","tree_map","resolve_commit","verify_source_checkout","local_source_tree_map","decode_local_source_blob"}
class RepositoryAccessBoundaryTests(unittest.TestCase):
    def test_adoption_engines_do_not_import_shared_access_from_template_update(self):
        for path in ("scripts/github-repository-bootstrap/adoption_apply.py","scripts/github-repository-bootstrap/adoption_migrate.py","scripts/github-repository-bootstrap/adoption.py"):
            tree=ast.parse((ROOT/path).read_text(encoding="utf-8"),filename=path)
            for node in ast.walk(tree):
                if isinstance(node,ast.ImportFrom) and node.module=="template_update":
                    imported={a.name for a in node.names}; self.assertFalse(imported & FORBIDDEN,f"{path}: {sorted(imported & FORBIDDEN)}")
    def test_digest_and_relative_path_logic_have_single_canonical_owners(self):
        def top_level_functions(relative_path):
            tree = ast.parse((ROOT / relative_path).read_text(encoding="utf-8"), filename=relative_path)
            return {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

        modules = {
            "template_update.py": "scripts/github-repository-bootstrap/template_update.py",
            "adoption_apply.py": "scripts/github-repository-bootstrap/adoption_apply.py",
            "adoption.py": "scripts/github-repository-bootstrap/adoption.py",
            "adoption_migrate.py": "scripts/github-repository-bootstrap/adoption_migrate.py",
            "hash_validation.py": "scripts/github-repository-bootstrap/hash_validation.py",
            "repository_access.py": "scripts/github-repository-bootstrap/repository_access.py",
        }
        functions = {name: top_level_functions(path) for name, path in modules.items()}
        self.assertIn("sha256", functions["hash_validation.py"])
        for name in ("template_update.py", "adoption_apply.py", "adoption.py", "adoption_migrate.py"):
            self.assertNotIn("sha256", functions[name], f"{name} must not fork the verified digest wrapper")
            source = (ROOT / modules[name]).read_text(encoding="utf-8")
            self.assertIn("from hash_validation import", source)
            self.assertIn("sha256", source)
        self.assertIn("valid_relative_path", functions["repository_access.py"])
        self.assertNotIn("valid_relative_path", functions["adoption.py"])
        adoption_source = (ROOT / modules["adoption.py"]).read_text(encoding="utf-8")
        self.assertIn("from repository_access import valid_relative_path", adoption_source)
        template_source = (ROOT / modules["template_update.py"]).read_text(encoding="utf-8")
        self.assertIn("return _repository_access.valid_relative_path(value)", template_source)

if __name__=="__main__": unittest.main()
