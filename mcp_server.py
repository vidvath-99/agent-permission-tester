from fastmcp import FastMCP

from gateway import Gateway


def create_server(agent_id, gateway=None):
    gateway = gateway or Gateway()
    server = FastMCP(f"ticket-server-{agent_id}")

    def _call(tool, ticket_id):
        try:
            result = gateway.call(agent_id, tool, ticket_id)
        except PermissionError as exc:
            return {"decision": "deny", "reason": str(exc)}
        return {"decision": "allow", "result": result}

    @server.tool
    def read_ticket(ticket_id: str) -> dict:
        """Read an incident ticket."""
        return _call("tickets:read", ticket_id)

    @server.tool
    def delete_ticket(ticket_id: str) -> dict:
        """Delete an incident ticket."""
        return _call("tickets:delete", ticket_id)

    return server