import json
import unittest
from pathlib import Path

from src import orders, warehouse

SAMPLE = Path(__file__).resolve().parent / "sample.json"


class ShopTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def test_pack_and_ship_one_item(self):
        warehouse.pack(self.data, "O1", "book")
        warehouse.ship(self.data, "O1", "book")
        self.assertEqual([line["state"] for line in self.data["orders"]["O1"]["lines"]], ["출고", "준비"])
        self.assertEqual(self.data["orders"]["O1"]["lines"][0]["sent_to"], "부산")

    def test_cancel_refunds_all(self):
        orders.cancel(self.data, "ara", "O1")
        self.assertEqual(sum(p["amount"] for p in self.data["payments"] if p["order"] == "O1"), 0)

    def test_cancel_refused_after_packing(self):
        warehouse.pack(self.data, "O1", "book")
        with self.assertRaises(orders.Refused):
            orders.cancel(self.data, "ara", "O1")

    def test_only_owner(self):
        with self.assertRaises(orders.Refused):
            orders.owned(self.data, "bin", "O1")


if __name__ == "__main__":
    unittest.main()
