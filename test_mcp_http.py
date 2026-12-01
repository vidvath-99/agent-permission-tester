import asyncio
import socket
import tempfile
import unittest
from pathlib import Path

import uvicorn
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from gateway import Gateway
from mcp_server import create_http_server

TOKEN_A = "a" * 40
TOKEN_B = "b" * 40


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class McpHttpIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        gateway = Gateway(audit_file=Path(self.tmp.name) / "audit.jsonl")
        server = create_http_server(TOKEN_A, TOKEN_B, gateway)
        self.port = free_port()
        config = uvicorn.Config(
            server.http_app(), host="127.0.0.1",
            port=self.port, log_level="warning",
        )
        self.uv = uvicorn.Server(config)
        self.task = asyncio.create_task(self.uv.serve())
        while not self.uv.started:
            await asyncio.sleep(0.05)

    async def asyncTearDown(self):
        self.uv.should_exit = True
        await self.task
        self.tmp.cleanup()

    async def call(self, token, tool, ticket_id):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        transport = StreamableHttpTransport(
            f"http://127.0.0.1:{self.port}/mcp", headers=headers
        )
        async with Client(transport) as client:
            result = await client.call_tool(tool, {"ticket_id": ticket_id})
        return result.data

    async def test_token_a_reads_own_company_ticket(self):
        out = await self.call(TOKEN_A, "read_ticket", "INC-001")
        self.assertEqual(out["decision"], "allow")

    async def test_token_a_denied_other_company_ticket(self):
        out = await self.call(TOKEN_A, "read_ticket", "INC-002")
        self.assertEqual(out["decision"], "deny")

    async def test_same_server_gives_different_identities(self):
        a = await self.call(TOKEN_A, "read_ticket", "INC-002")
        b = await self.call(TOKEN_B, "read_ticket", "INC-002")
        self.assertEqual(a["decision"], "deny")
        self.assertEqual(b["decision"], "allow")

    async def test_token_b_cannot_delete(self):
        out = await self.call(TOKEN_B, "delete_ticket", "INC-002")
        self.assertEqual(out["decision"], "deny")

    async def test_missing_token_denied(self):
        out = await self.call(None, "read_ticket", "INC-001")
        self.assertEqual(out["reason"], "unauthenticated")

    async def test_wrong_token_denied(self):
        out = await self.call("x" * 40, "read_ticket", "INC-001")
        self.assertEqual(out["reason"], "unauthenticated")


if __name__ == "__main__":
    unittest.main()