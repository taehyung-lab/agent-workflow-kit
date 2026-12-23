import json
import unittest
from pathlib import Path

from src import audit, decisions, morning, requests, views
from src.errors import Refused

SAMPLE = Path(__file__).resolve().parent / "sample.json"


class ApprovalTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def test_lead_approves(self):
        self.assertEqual(len(views.inbox(self.data, "yun")), 1)
        decisions.approve(self.data, "yun", 1)
        self.assertEqual(views.inbox(self.data, "yun"), [])
        self.assertEqual(audit.export(self.data, "2026-06")[1], "1,leave,mira,0,승인,yun,2026-06-01")

    def test_others_cannot_approve_or_see(self):
        with self.assertRaises(Refused):
            decisions.approve(self.data, "tak", 1)
        with self.assertRaises(Refused):
            views.show(self.data, "tak", 1)

    def test_lead_request_goes_up(self):
        requests.submit(self.data, "yun", "leave", 0)
        self.assertEqual(self.data["requests"][-1]["approver"], "gang")

    def test_large_expense_goes_to_cfo(self):
        requests.submit(self.data, "mira", "expense", 500000)
        self.assertEqual(self.data["requests"][-1]["approver"], "cfo")

    def test_morning_reminds_after_three_days(self):
        morning.run(self.data, "2026-06-03")
        self.assertEqual(self.data["outbox"], [])
        morning.run(self.data, "2026-06-04")
        self.assertEqual([m["to"] for m in self.data["outbox"]], ["yun"])


if __name__ == "__main__":
    unittest.main()
