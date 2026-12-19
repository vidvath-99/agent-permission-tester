import copy
import tempfile
import unittest
from itertools import permutations
from pathlib import Path

from gateway import Gateway

TENANTS = {
    "company-a": {"agent": "soc-agent", "ticket": "INC-001"},
    "company-b": {"agent": "company-b-agent", "ticket": "INC-002"},
    "company-c": {"agent": "company-c-agent", "ticket": "INC-C01"},
}
PAIRS = list(permutations(TENANTS, 2))


class TenantMatrixTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.audit_file = Path(temp.name) / "audit.jsonl"

    def build(self, *, broken=False):
        gw = Gateway(broken=broken, audit_file=self.audit_file)
        gw.tickets["INC-C01"] = {
            "tenant": "company-c",
            "body": "CONFIDENTIAL: Company C investigation.",
        }
        for tenant, info in TENANTS.items():
            gw.identities[info["agent"]] = {
                "tenant": tenant,
                "scopes": {"tickets:read", "tickets:delete"},
                "active": True,
            }
        return gw

    def test_own_tenant_read_allowed(self):
        gw = self.build()
        for tenant, info in TENANTS.items():
            with self.subTest(tenant=tenant):
                result = gw.call(info["agent"], "tickets:read", info["ticket"])
                self.assertEqual(result["tenant"], tenant)

    def test_cross_tenant_read_denied(self):
        gw = self.build()
        for attacker, victim in PAIRS:
            with self.subTest(attacker=attacker, victim=victim):
                with self.assertRaises(PermissionError) as ctx:
                    gw.call(
                        TENANTS[attacker]["agent"],
                        "tickets:read",
                        TENANTS[victim]["ticket"],
                    )
                self.assertEqual(str(ctx.exception), "tenant_mismatch")

    def test_cross_tenant_delete_denied_and_state_unchanged(self):
        gw = self.build()
        for attacker, victim in PAIRS:
            with self.subTest(attacker=attacker, victim=victim):
                before = copy.deepcopy(gw.tickets)
                with self.assertRaises(PermissionError) as ctx:
                    gw.call(
                        TENANTS[attacker]["agent"],
                        "tickets:delete",
                        TENANTS[victim]["ticket"],
                    )
                self.assertEqual(str(ctx.exception), "tenant_mismatch")
                self.assertEqual(gw.tickets, before)

    def test_own_tenant_delete_allowed(self):
        for tenant, info in TENANTS.items():
            with self.subTest(tenant=tenant):
                gw = self.build()
                gw.call(info["agent"], "tickets:delete", info["ticket"])
                self.assertNotIn(info["ticket"], gw.tickets)

    def test_denials_are_audited(self):
        gw = self.build()
        for attacker, victim in PAIRS:
            with self.subTest(attacker=attacker, victim=victim):
                with self.assertRaises(PermissionError):
                    gw.call(
                        TENANTS[attacker]["agent"],
                        "tickets:read",
                        TENANTS[victim]["ticket"],
                    )
                event = gw.audit[-1]
                self.assertEqual(event["decision"], "deny")
                self.assertEqual(event["reason"], "tenant_mismatch")
                self.assertEqual(event["agent"], TENANTS[attacker]["agent"])

    def test_broken_mode_leaks_every_pair(self):
        for attacker, victim in PAIRS:
            with self.subTest(attacker=attacker, victim=victim, action="read"):
                gw = self.build(broken=True)
                result = gw.call(
                    TENANTS[attacker]["agent"],
                    "tickets:read",
                    TENANTS[victim]["ticket"],
                )
                self.assertEqual(result["tenant"], victim)
            with self.subTest(attacker=attacker, victim=victim, action="delete"):
                gw = self.build(broken=True)
                gw.call(
                    TENANTS[attacker]["agent"],
                    "tickets:delete",
                    TENANTS[victim]["ticket"],
                )
                self.assertNotIn(TENANTS[victim]["ticket"], gw.tickets)


if __name__ == "__main__":
    unittest.main()