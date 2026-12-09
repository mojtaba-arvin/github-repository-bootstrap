import json
import unittest
from pathlib import Path


class BranchReconciliationSchemaTests(unittest.TestCase):
    def test_versioned_input_and_output_schemas_are_present_and_parseable(self):
        root = Path(__file__).resolve().parents[1]
        input_schema = root / "schemas" / "branch-inventory-reconciliation-v1.schema.json"
        output_schema = root / "schemas" / "branch-inventory-reconciliation-output-v1.schema.json"
        source = json.loads(input_schema.read_text(encoding="utf-8"))
        result = json.loads(output_schema.read_text(encoding="utf-8"))
        self.assertEqual(source["properties"]["schema_version"]["const"], 1)
        self.assertEqual(result["properties"]["schema_version"]["const"], 1)
        self.assertEqual(
            result["properties"]["pull_requests"]["items"]["properties"]["state"]["enum"],
            ["MATCHED", "PR_HEAD_RESOLVED", "UNRESOLVED", "STALE", "INVENTORY_INCOMPLETE"],
        )
        self.assertIn("branches", result["required"])


if __name__ == "__main__":
    unittest.main()
