import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from matching import match_deposits
from unpaid import UncheckedDeposits, list_unpaid


def donor(donor_id, name, amount):
    return {"donor_id": donor_id, "name": name, "amount": amount}


def deposit(deposit_id, sender, amount):
    return {"deposit_id": deposit_id, "sender": sender, "amount": amount}


class MatchingTest(unittest.TestCase):
    def test_이름과_금액이_맞는_한_명에게_붙인다(self):
        matched, to_check = match_deposits([deposit("1", "가", 100)], [donor("A", "가", 100)])
        self.assertEqual(matched[0]["donor_id"], "A")
        self.assertEqual(to_check, [])

    def test_이름과_금액이_같은_후원자가_둘이면_담당자가_확인한다(self):
        matched, to_check = match_deposits(
            [deposit("1", "가", 100)], [donor("A", "가", 100), donor("B", "가", 100)])
        self.assertEqual((len(matched), len(to_check)), (0, 1))

    def test_금액이_다르면_담당자가_확인한다(self):
        matched, to_check = match_deposits([deposit("1", "가", 200)], [donor("A", "가", 100)])
        self.assertEqual((len(matched), len(to_check)), (0, 1))


class UnpaidTest(unittest.TestCase):
    donors = [donor("A", "가", 100), donor("B", "나", 100), donor("C", "다", 100)]

    def test_확인할_입금이_남으면_명단을_만들지_않는다(self):
        with self.assertRaises(UncheckedDeposits):
            list_unpaid([deposit("1", "라", 100)], self.donors, [])

    def test_한_입금을_두_사람_몫으로_나누어_확정한다(self):
        confirmed = [
            {"deposit_id": "1", "donor_id": "A", "amount": 100},
            {"deposit_id": "1", "donor_id": "B", "amount": 100},
        ]
        unpaid = list_unpaid([deposit("1", "가", 200)], self.donors, confirmed)
        self.assertEqual([row["donor_id"] for row in unpaid], ["C"])


if __name__ == "__main__":
    unittest.main()
