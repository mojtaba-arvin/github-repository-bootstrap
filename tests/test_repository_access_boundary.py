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
if __name__=="__main__": unittest.main()
