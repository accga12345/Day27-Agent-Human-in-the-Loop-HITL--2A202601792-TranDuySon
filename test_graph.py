import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import graph as workflow


class HitlGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.temp_dir.name) / "audit_log.json"
        self.audit_patch = patch.object(workflow, "AUDIT_LOG_PATH", self.audit_path)
        self.audit_patch.start()
        self.graph = workflow.build_graph()

    def tearDown(self):
        self.audit_patch.stop()
        self.temp_dir.cleanup()

    def test_high_risk_policy_interrupts_despite_high_confidence(self):
        config = {"configurable": {"thread_id": "high-risk"}}
        self.graph.invoke({"customer_id": "CUST_HIGH"}, config)
        snapshot = self.graph.get_state(config)
        self.assertEqual(snapshot.values["proposed_action"], "increase_credit_limit")
        self.assertEqual(snapshot.next, ("execute_high_risk_action",))
        self.assertNotIn("execution_status", snapshot.values)

    def test_low_risk_high_confidence_executes_automatically(self):
        config = {"configurable": {"thread_id": "low-risk"}}
        result = self.graph.invoke({"customer_id": "CUST001"}, config)
        self.assertIn("Executed automatically: send_email", result["execution_status"])
        entries = json.loads(self.audit_path.read_text(encoding="utf-8"))
        self.assertEqual(entries[0]["decision"], "auto_execute")

    def test_low_confidence_requires_review_then_rejects(self):
        config = {"configurable": {"thread_id": "low-confidence"}}
        self.graph.invoke({"customer_id": "CUST_LOW_CONF"}, config)
        self.graph.update_state(config, {"human_decision": "reject", "reviewer_id": "reviewer_01"})
        result = self.graph.invoke(None, config)
        self.assertIn("Aborted by reviewer", result["execution_status"])
        entries = json.loads(self.audit_path.read_text(encoding="utf-8"))
        self.assertEqual(entries[0]["reviewer_id"], "reviewer_01")
        self.assertEqual(entries[0]["decision"], "reject")


if __name__ == "__main__":
    unittest.main()
