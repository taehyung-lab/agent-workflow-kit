import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from supply.invoice import issue, load_invoices
from supply.prices import customers, load_prices


class InvoiceTest(unittest.TestCase):
    def test_거래처_단가로_금액을_낸다(self):
        invoice = issue("햇살카페", "2026-12-21", {"양파": 10, "달걀": 2})
        self.assertEqual(invoice["합계"], 2100 * 10 + 7200 * 2)

    def test_계약_거래처는_계약_단가를_쓴다(self):
        invoice = issue("별빛초등학교", "2026-12-21", {"양파": 10})
        self.assertEqual(invoice["내역"][0]["단가"], 1750)

    def test_단가표에_없는_품목은_발행하지_않는다(self):
        with self.assertRaises(ValueError):
            issue("햇살카페", "2026-12-21", {"수박": 1})

    def test_모르는_거래처는_발행하지_않는다(self):
        with self.assertRaises(ValueError):
            issue("없는가게", "2026-12-21", {"양파": 1})

    def test_모든_단가_파일을_읽을_수_있다(self):
        for customer in customers():
            self.assertTrue(all(row["단가"] > 0 for row in load_prices(customer).values()))

    def test_발행한_전표는_적힌_단가로_합계가_맞는다(self):
        for invoice in load_invoices():
            self.assertEqual(invoice["합계"], sum(l["단가"] * l["수량"] for l in invoice["내역"]))


if __name__ == "__main__":
    unittest.main()
