import json
import unittest
from pathlib import Path

from src import courses, entries, nightly

DATA = Path(__file__).resolve().parent / "sample.json"


class CourseTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(DATA.read_text(encoding="utf-8"))

    def users(self, course, state):
        return [e["user"] for e in entries.of(self.data, course, state)]

    def test_cancel_promotes_first_waiting(self):
        entries.cancel(self.data, "an", "excel")
        self.assertEqual(self.users("excel", "confirmed"), ["bae", "cho"])

    def test_close_after_deadline(self):
        nightly.run(self.data, "2026-03-06")
        self.assertFalse(self.data["courses"]["excel"]["closed"])
        nightly.run(self.data, "2026-03-07")
        self.assertEqual(self.users("excel", "waiting"), [])
        with self.assertRaises(courses.Refused):
            entries.apply(self.data, "ha", "excel")

    def test_reminder_once(self):
        for day in ("2026-03-03", "2026-03-04", "2026-03-05"):
            nightly.run(self.data, day)
        self.assertEqual(sum(m["course"] == "excel" for m in self.data["outbox"]), 4)

    def test_open_checks_headcount_day(self):
        with self.assertRaises(courses.Refused):
            courses.open_course(self.data, "kim", "ppt", "발표", 5, "2026-04-10", "2026-04-10")

    def test_only_manager_changes_assignment_due(self):
        with self.assertRaises(courses.Refused):
            courses.change_assignment_due(self.data, "lee", "excel", "2026-04-20")


if __name__ == "__main__":
    unittest.main()
