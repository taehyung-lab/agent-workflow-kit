import json
import unittest
from pathlib import Path

from studio.classes import Refused, cancel

DATA = Path(__file__).resolve().parent.parent / "data.json"


class CancelTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(DATA.read_text(encoding="utf-8"))

    def test_booked_member_gets_message_and_pass(self):
        cancel(self.data, "C1")
        self.assertEqual([m["to"] for m in self.data["outbox"]], ["010-1111-0001"])
        self.assertEqual(self.data["members"]["han"]["passes"], 4)
        self.assertEqual(self.data["members"]["noh"]["passes"], 1)

    def test_all_bookings_are_cancelled(self):
        cancel(self.data, "C1")
        self.assertEqual({b["state"] for b in self.data["bookings"] if b["class"] == "C1"}, {"취소"})

    def test_finished_or_cancelled_class_is_refused(self):
        with self.assertRaises(Refused):
            cancel(self.data, "C3")
        cancel(self.data, "C2")
        with self.assertRaises(Refused):
            cancel(self.data, "C2")


if __name__ == "__main__":
    unittest.main()
