import secrets

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers

from gateway import Gateway


def _decide(gateway, agent_id, tool, ticket_id):
    try:
        result = gateway.call(agent_id, tool, ticket_id)
    except PermissionError as exc:
        return {"decision": "deny", "reason": str(exc)}
    return {"decision": "allow", "result": result}


def create_server(agent_id, gateway=None):
    gateway = gateway or Gateway()
    server = FastMCP(f"ticket-server-{agent_id}")

    @server.tool
    def read_ticket(ticket_id: str) -> dict:
        """Read an incident ticket."""
        return _decide(gateway, agent_id, "tickets:read", ticket_id)

    @server.tool
    def delete_ticket(ticket_id: str) -> dict:
        """Delete an incident ticket."""
        return _decide(gateway, agent_id, "tickets:delete", ticket_id)

    return server


def create_http_server(token_a, token_b, gateway=None):
    if len(token_a) < 32 or len(token_b) < 32 or token_a == token_b:
        raise RuntimeError(
            "Tokens must be distinct and at least 32 characters."
        )

    gateway = gateway or Gateway()
    gateway.identities["company-b-agent"] = {
        "tenant": "company-b",
        "scopes": {"tickets:read"},
        "active": True,
    }
    server = FastMCP("ticket-server-http")

    def _agent_from_request():
        header = get_http_headers(include={"authorization"}).get(
            "authorization", ""
        )
        scheme, _, supplied = header.partition(" ")
        if scheme.lower() != "bearer" or not supplied:
            return None
        supplied = supplied.strip().encode("utf-8")
        found = None
        for token, agent_id in (
            (token_a, "soc-agent"),
            (token_b, "company-b-agent"),
        ):
            if secrets.compare_digest(supplied, token.encode("utf-8")):
                found = agent_id
        return found

    def _run(tool, ticket_id):
        agent_id = _agent_from_request()
        if agent_id is None:
            return {"decision": "deny", "reason": "unauthenticated"}
        return _decide(gateway, agent_id, tool, ticket_id)

    @server.tool
    def read_ticket(ticket_id: str) -> dict:
        """Read an incident ticket."""
        return _run("tickets:read", ticket_id)

    @server.tool
    def delete_ticket(ticket_id: str) -> dict:
        """Delete an incident ticket."""
        return _run("tickets:delete", ticket_id)

    return server