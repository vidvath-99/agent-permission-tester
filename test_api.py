import copy
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import create_app
from gateway import Gateway


class APIPermissionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        token_a = secrets.token_urlsafe(32)
        token_b = secrets.token_urlsafe(32)

        self.headers_a = {"Authorization": f"Bearer {token_a}"}
        self.headers_b = {"Authorization": f"Bearer {token_b}"}

        audit_file = Path(temp.name) / "audit.jsonl"

        def build_gateway(*, broken=False):
            return Gateway(
                broken=broken,
                audit_file=audit_file,
            )

        with patch.dict(
            os.environ,
            {
                "DEMO_TOKEN_A": token_a,
                "DEMO_TOKEN_B": token_b,
            },
        ):
            with patch("api.Gateway", side_effect=build_gateway):
                self.app = create_app()

        self.client = self.enterContext(TestClient(self.app))

    def test_explicit_audit_file_is_used(self):
        with tempfile.TemporaryDirectory() as directory:
            audit_file = Path(directory) / "explicit-audit.jsonl"
            token_a = secrets.token_urlsafe(32)
            token_b = secrets.token_urlsafe(32)

            with patch.dict(
                os.environ,
                {
                    "DEMO_TOKEN_A": token_a,
                    "DEMO_TOKEN_B": token_b,
                },
            ):
                app = create_app(audit_file=audit_file)

            with TestClient(app) as client:
                response = client.get(
                    "/tickets/INC-001",
                    headers={"Authorization": f"Bearer {token_a}"},
                )

            self.assertEqual(response.status_code, 200)
            self.assertTrue(audit_file.is_file())

            records = [
                line
                for line in audit_file.read_text(
                    encoding="utf-8"
                ).splitlines()
                if line.strip()
            ]
            self.assertEqual(len(records), 1)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_missing_credentials_blocked(self):
        response = self.client.get("/tickets/INC-001")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.headers.get("www-authenticate"),
            "Bearer",
        )

    def test_invalid_credentials_blocked(self):
        response = self.client.get(
            "/tickets/INC-001",
            headers={"Authorization": "Bearer invalid-test-token"},
        )
        self.assertEqual(response.status_code, 401)

    def test_company_a_read_allowed(self):
        response = self.client.get(
            "/tickets/INC-001",
            headers=self.headers_a,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tenant"], "company-a")

    def test_company_b_read_allowed(self):
        response = self.client.get(
            "/tickets/INC-002",
            headers=self.headers_b,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tenant"], "company-b")

    def test_cross_company_reads_blocked_both_directions(self):
        cases = (
            (self.headers_a, "INC-002"),
            (self.headers_b, "INC-001"),
        )

        for headers, ticket_id in cases:
            with self.subTest(ticket=ticket_id):
                response = self.client.get(
                    f"/tickets/{ticket_id}",
                    headers=headers,
                )
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    response.json(),
                    {"detail": "Ticket unavailable"},
                )

    def test_missing_and_cross_company_responses_match(self):
        forbidden = self.client.get(
            "/tickets/INC-002",
            headers=self.headers_a,
        )
        missing = self.client.get(
            "/tickets/DOES-NOT-EXIST",
            headers=self.headers_a,
        )
        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(forbidden.json(), missing.json())

    def test_delete_blocked_and_state_unchanged(self):
        before = copy.deepcopy(self.app.state.gateway.tickets)

        response = self.client.delete(
            "/tickets/INC-001",
            headers=self.headers_a,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.app.state.gateway.tickets,
            before,
        )

        read = self.client.get(
            "/tickets/INC-001",
            headers=self.headers_a,
        )
        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json(), before["INC-001"])

    def test_revocation_blocks_next_request(self):
        first = self.client.get(
            "/tickets/INC-001",
            headers=self.headers_a,
        )
        self.assertEqual(first.status_code, 200)

        self.app.state.gateway.identities["soc-agent"]["active"] = False

        second = self.client.get(
            "/tickets/INC-001",
            headers=self.headers_a,
        )
        self.assertEqual(second.status_code, 403)

    def test_delete_requires_credentials(self):
        response = self.client.delete("/tickets/INC-001")
        self.assertEqual(response.status_code, 401)
        self.assertIn("INC-001", self.app.state.gateway.tickets)

    def test_cross_company_delete_blocked_and_state_unchanged(self):
        cases = (
            (self.headers_a, "INC-002"),
            (self.headers_b, "INC-001"),
        )

        for headers, ticket_id in cases:
            with self.subTest(ticket=ticket_id):
                before = copy.deepcopy(self.app.state.gateway.tickets)
                response = self.client.delete(
                    f"/tickets/{ticket_id}",
                    headers=headers,
                )
                self.assertEqual(response.status_code, 403)
                self.assertEqual(self.app.state.gateway.tickets, before)

    def test_company_b_revocation_blocks_next_request(self):
        first = self.client.get("/tickets/INC-002", headers=self.headers_b)
        self.assertEqual(first.status_code, 200)

        self.app.state.gateway.identities["company-b-agent"]["active"] = False

        second = self.client.get("/tickets/INC-002", headers=self.headers_b)
        self.assertEqual(second.status_code, 403)

    def test_cross_company_and_missing_look_identical_both_ways(self):
        cases = (
            (self.headers_a, "INC-002"),
            (self.headers_b, "INC-001"),
        )

        for headers, other_ticket in cases:
            with self.subTest(ticket=other_ticket):
                cross = self.client.get(
                    f"/tickets/{other_ticket}", headers=headers
                )
                missing = self.client.get(
                    "/tickets/DOES-NOT-EXIST", headers=headers
                )
                self.assertEqual(cross.status_code, missing.status_code)
                self.assertEqual(cross.json(), missing.json())
                self.assertEqual(
                    cross.headers.get("content-type"),
                    missing.headers.get("content-type"),
                )
                self.assertEqual(
                    cross.headers.get("content-length"),
                    missing.headers.get("content-length"),
                )
                
    def test_ticket_id_variants_do_not_bypass_tenant_check(self):
        variants = (
            "inc-002",
            "INC-002%20",
            "%49NC-002",
            "INC-002%2F",
            "INC-002%2e",
        )

        for variant in variants:
            with self.subTest(ticket=variant):
                response = self.client.get(
                    f"/tickets/{variant}",
                    headers=self.headers_a,
                )
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("CONFIDENTIAL", response.text)
                self.assertNotIn("company-b", response.text)

    def test_client_supplied_tenant_hints_are_ignored(self):
        headers = {
            **self.headers_a,
            "X-Tenant": "company-b",
            "X-Agent-Id": "company-b-agent",
        }
        before = copy.deepcopy(self.app.state.gateway.tickets)

        read = self.client.get(
            "/tickets/INC-002?tenant=company-b",
            headers=headers,
        )
        self.assertEqual(read.status_code, 404)
        self.assertNotIn("CONFIDENTIAL", read.text)

        delete = self.client.delete(
            "/tickets/INC-002?tenant=company-b",
            headers=headers,
        )
        self.assertEqual(delete.status_code, 403)
        self.assertEqual(self.app.state.gateway.tickets, before)
    def test_ticket_id_variants_do_not_bypass_tenant_check(self):
        variants = (
            "inc-002",
            "INC-002%20",
            "%49NC-002",
            "INC-002%2F",
            "INC-002%2e",
        )

        for variant in variants:
            with self.subTest(ticket=variant):
                response = self.client.get(
                    f"/tickets/{variant}",
                    headers=self.headers_a,
                )
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("CONFIDENTIAL", response.text)
                self.assertNotIn("company-b", response.text)

    def test_client_supplied_tenant_hints_are_ignored(self):
        headers = {
            **self.headers_a,
            "X-Tenant": "company-b",
            "X-Agent-Id": "company-b-agent",
        }
        before = copy.deepcopy(self.app.state.gateway.tickets)

        read = self.client.get(
            "/tickets/INC-002?tenant=company-b",
            headers=headers,
        )
        self.assertEqual(read.status_code, 404)
        self.assertNotIn("CONFIDENTIAL", read.text)

        delete = self.client.delete(
            "/tickets/INC-002?tenant=company-b",
            headers=headers,
        )
        self.assertEqual(delete.status_code, 403)
        self.assertEqual(self.app.state.gateway.tickets, before)
        
    def test_tampering_attempts_are_audited_as_authenticated_agent(self):
        import json

        gateway = self.app.state.gateway

        control = self.client.get("/tickets/INC-002", headers=self.headers_a)
        self.assertEqual(control.status_code, 404)
        expected_agent = gateway.audit[-1]["agent"]

        start = len(gateway.audit)
        spoofed = {
            **self.headers_a,
            "X-Tenant": "company-b",
            "X-Agent-Id": "company-b-agent",
        }

        self.client.get("/tickets/INC-002?tenant=company-b", headers=spoofed)
        self.client.delete("/tickets/INC-002?tenant=company-b", headers=spoofed)
        for variant in ("inc-002", "INC-002%20", "%49NC-002"):
            self.client.get(f"/tickets/{variant}", headers=self.headers_a)

        events = gateway.audit[start:]
        self.assertEqual(len(events), 5)

        allowed_reasons = {
            "tenant_mismatch",
            "resource_unavailable",
            "missing_permission",
        }
        for event in events:
            self.assertEqual(event["agent"], expected_agent)
            self.assertEqual(event["decision"], "deny")
            self.assertIn(event["reason"], allowed_reasons)
            self.assertNotIn("CONFIDENTIAL", json.dumps(event))
            self.assertNotEqual(event["agent"], "company-b-agent")

        lines = gateway.audit_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line) for line in lines[-5:]], events)

if __name__ == "__main__":
    unittest.main(verbosity=2)
