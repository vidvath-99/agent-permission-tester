import json
import tempfile
import unittest
from pathlib import Path

from gateway import Gateway


class AuditTenantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.audit_file = Path(self.tmp.name) / "audit.jsonl"
        self.gw = Gateway(audit_file=self.audit_file)
        self.gw.identities["agent-b"] = {
            "tenant": "company-b",
            "scopes": {"tickets:read", "tickets:delete"},
            "active": True,
        }
        self.gw.identities["revoked-a"] = {
            "tenant": "company-a",
            "scopes": {"tickets:read"},
            "active": False,
        }

    def attempt(self, agent, tool, ticket):
        try:
            self.gw.call(agent, tool, ticket)
        except PermissionError:
            pass

    def test_every_event_records_caller_tenant(self):
        cases = [
            ("soc-agent", "tickets:read", "INC-001", "allow", "company-a"),
            ("soc-agent", "tickets:read", "INC-002", "deny", "company-a"),
            ("soc-agent", "tickets:delete", "INC-001", "deny", "company-a"),
            ("agent-b", "tickets:read", "INC-002", "allow", "company-b"),
            ("agent-b", "tickets:delete", "INC-001", "deny", "company-b"),
            ("revoked-a", "tickets:read", "INC-001", "deny", "company-a"),
        ]
        for agent, tool, ticket, decision, tenant in cases:
            with self.subTest(agent=agent, tool=tool, ticket=ticket):
                self.attempt(agent, tool, ticket)
                event = self.gw.audit[-1]
                self.assertEqual(event["agent"], agent)
                self.assertEqual(event["decision"], decision)
                self.assertEqual(event["tenant"], tenant)

    def test_unknown_agent_logs_no_tenant(self):
        self.attempt("ghost", "tickets:read", "INC-001")
        event = self.gw.audit[-1]
        self.assertEqual(event["reason"], "unknown_identity")
        self.assertIsNone(event["tenant"])

    def test_audit_file_matches_memory(self):
        self.attempt("soc-agent", "tickets:read", "INC-002")
        self.attempt("ghost", "tickets:read", "INC-001")
        lines = self.audit_file.read_text(encoding="utf-8").splitlines()
        on_disk = [json.loads(line) for line in lines]
        self.assertEqual(on_disk, self.gw.audit)
        self.assertEqual([e["tenant"] for e in on_disk], ["company-a", None])


if __name__ == "__main__":
    unittest.main()
