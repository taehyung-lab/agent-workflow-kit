import unittest
from datetime import date

from laundry.items import Item, due_today, promised_on
from laundry.pricing import price


class ReceptionTest(unittest.TestCase):
    def test_promised_date(self):
        shirt = Item(1001, "가", "0000", "셔츠", date(2026, 12, 1))
        jacket = Item(1002, "나", "0000", "코트", date(2026, 12, 1), leather=True)
        self.assertEqual(promised_on(shirt), date(2026, 12, 4))
        self.assertEqual(promised_on(jacket), date(2026, 12, 11))

    def test_morning_list_is_sorted_by_name(self):
        items = [
            Item(1001, "하은", "0000", "셔츠", date(2026, 12, 1)),
            Item(1002, "강우", "0000", "바지", date(2026, 12, 1)),
        ]
        self.assertEqual([i.customer for i in due_today(items, date(2026, 12, 4))], ["강우", "하은"])

    def test_price(self):
        self.assertEqual(price("셔츠"), 2500)
        self.assertEqual(price("코트", leather=True), 39000)
        with self.assertRaises(ValueError):
            price("한복")


if __name__ == "__main__":
    unittest.main()
