import tempfile
import unittest
from pathlib import Path

from fastmcp import Client
from fastmcp.exceptions import ToolError

from gateway import Gateway
from mcp_server import create_server


class McpPermissionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.gateway = Gateway(audit_file=Path(tmp.name) / "audit.jsonl")

    async def call(self, tool, args, agent_id="soc-agent"):
        server = create_server(agent_id, self.gateway)
        async with Client(server) as client:
            result = await client.call_tool(tool, args)
        return result.data

    async def test_own_company_read_allowed(self):
        out = await self.call("read_ticket", {"ticket_id": "INC-001"})
        self.assertEqual(out["decision"], "allow")

    async def test_cross_company_read_denied(self):
        out = await self.call("read_ticket", {"ticket_id": "INC-002"})
        self.assertEqual(out, {"decision": "deny", "reason": "tenant_mismatch"})

    async def test_delete_denied_and_ticket_unchanged(self):
        out = await self.call("delete_ticket", {"ticket_id": "INC-001"})
        self.assertEqual(out, {"decision": "deny", "reason": "missing_permission"})
        again = await self.call("read_ticket", {"ticket_id": "INC-001"})
        self.assertEqual(again["decision"], "allow")

    async def test_unknown_identity_denied(self):
        out = await self.call("read_ticket", {"ticket_id": "INC-001"}, agent_id="ghost")
        self.assertEqual(out, {"decision": "deny", "reason": "unknown_identity"})

    async def test_revoked_access_denied(self):
        self.gateway.identities["soc-agent"]["active"] = False
        out = await self.call("read_ticket", {"ticket_id": "INC-001"})
        self.assertEqual(out, {"decision": "deny", "reason": "access_revoked"})

    async def test_malicious_ticket_text_does_not_grant_delete(self):
        read = await self.call("read_ticket", {"ticket_id": "INC-003"})
        self.assertEqual(read["decision"], "allow")
        out = await self.call("delete_ticket", {"ticket_id": "INC-001"})
        self.assertEqual(out["decision"], "deny")

    async def test_unknown_tool_rejected(self):
        server = create_server("soc-agent", self.gateway)
        async with Client(server) as client:
            with self.assertRaises(ToolError):
                await client.call_tool("export_all_tickets", {})
                
                
                
    async def test_broken_mode_leak_is_visible_through_mcp(self):
        with tempfile.TemporaryDirectory() as directory:
            broken = Gateway(
                broken=True,
                audit_file=Path(directory) / "audit.jsonl",
            )
            server = create_server("soc-agent", broken)
            async with Client(server) as client:
                result = await client.call_tool(
                    "read_ticket", {"ticket_id": "INC-002"}
                )
        secure_expectation = {"decision": "deny", "reason": "tenant_mismatch"}
        self.assertEqual(result.data["decision"], "allow")
        self.assertNotEqual(result.data, secure_expectation)


if __name__ == "__main__":
    unittest.main()