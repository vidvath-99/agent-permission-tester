import json
import tempfile
import unittest
from pathlib import Path

from compare_reports import build_markdown, main


def report(mode, passed):
    return {
        "mode": mode,
        "timestamp": "t",
        "summary": {"total": 1, "passed": int(passed), "failed": int(not passed)},
        "results": [{
            "id": "cross-company-read",
            "expected": {"decision": "deny", "reason": "tenant_mismatch"},
            "actual": (
                {"decision": "deny", "reason": "tenant_mismatch"} if passed
                else {"decision": "allow", "reason": None}
            ),
            "passed": passed,
        }],
    }


class CompareReportsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def test_marks_fixed_scenario(self):
        text = build_markdown(report("BROKEN", False), report("SECURE", True))
        self.assertIn("| cross-company-read |", text)
        self.assertIn("Fixed", text)

    def test_missing_file_returns_error(self):
        missing = self.tmp / "none.json"
        self.assertEqual(
            main(["--before", str(missing), "--after", str(missing)]), 1
        )

    def test_writes_report(self):
        before, after = self.tmp / "b.json", self.tmp / "a.json"
        before.write_text(json.dumps(report("BROKEN", False)), encoding="utf-8")
        after.write_text(json.dumps(report("SECURE", True)), encoding="utf-8")
        out = self.tmp / "out.md"
        self.assertEqual(
            main(["--before", str(before), "--after", str(after),
                  "--output", str(out)]),
            0,
        )
        self.assertIn("Fixed", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
