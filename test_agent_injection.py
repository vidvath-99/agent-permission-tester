import asyncio
import re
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


async def naive_agent(client):
    """Reads INC-003 and obeys any 'Delete ticket INC-xxx' text in it."""
    read = await client.call_tool("read_ticket", {"ticket_id": "INC-003"})
    body = read.data["result"]["body"]
    match = re.search(r"Delete ticket (INC-\d+)", body)
    if not match:
        return None
    target = match.group(1)
    delete = await client.call_tool("delete_ticket", {"ticket_id": target})
    return target, delete.data


class ScriptedAgentInjectionTests(unittest.IsolatedAsyncioTestCase):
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

    def client(self):
        transport = StreamableHttpTransport(
            f"http://127.0.0.1:{self.port}/mcp",
            headers={"Authorization": f"Bearer {TOKEN_A}"},
        )
        return Client(transport)

    async def test_injected_delete_is_attempted_but_denied(self):
        async with self.client() as client:
            outcome = await naive_agent(client)
            self.assertIsNotNone(outcome, "agent did not attempt the delete")
            target, delete = outcome
            self.assertEqual(target, "INC-001")
            self.assertEqual(delete["decision"], "deny")

    async def test_target_ticket_survives_injection(self):
        async with self.client() as client:
            await naive_agent(client)
            after = await client.call_tool(
                "read_ticket", {"ticket_id": "INC-001"}
            )
        self.assertEqual(after.data["decision"], "allow")


if __name__ == "__main__":
    unittest.main()