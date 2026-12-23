import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from care import schedule
from care.store import Store


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        for name in ("contracts.json", "visits.json"):
            shutil.copy(ROOT / "data" / name, self.folder.name)
        self.store = Store(self.folder.name)

    def test_완료하면_주기만큼_뒤에_다음_방문이_잡힌다(self):
        following = schedule.complete(self.store, "V-009", date(2026, 12, 22))
        self.assertEqual(following["due_date"], "2027-04-22")
        self.assertEqual(following["status"], "예정")

    def test_얼음정수기를_설치하면_첫_방문이_잡힌다(self):
        visit = schedule.install(self.store, "C-201", "문서하", "얼음정수기", date(2026, 12, 21))
        self.assertEqual(visit["due_date"], "2027-06-21")

    def test_같은_날이_없으면_마지막_날로_한다(self):
        self.assertEqual(schedule.add_months(date(2026, 8, 31), 6), date(2027, 2, 28))

    def test_지연_건이_먼저_나온다(self):
        rows = schedule.visit_list(self.store, date(2026, 12, 21))
        self.assertEqual([row["status"] for row in rows], ["지연", "예정", "확정"])

    def test_확정하면_날짜와_시간이_저장된다(self):
        schedule.confirm(self.store, "V-010", date(2027, 1, 4), "10:30")
        self.store.save()
        saved = Store(self.folder.name).visit("V-010")
        self.assertEqual((saved["due_date"], saved["time"], saved["status"]), ("2027-01-04", "10:30", "확정"))

    def test_완료한_방문은_다시_완료할_수_없다(self):
        with self.assertRaises(ValueError):
            schedule.complete(self.store, "V-001", date(2026, 12, 21))

    def test_확인서에_다음_예정일이_적힌다(self):
        following = schedule.complete(self.store, "V-009", date(2026, 12, 22))
        text = schedule.certificate(self.store, self.store.visit("V-009"), following)
        self.assertIn("다음 예정일 2027-04-22", text)

    def test_계약마다_완료되지_않은_방문은_한_건이다(self):
        opened = [v["contract"] for v in self.store.visits if v["status"] != "완료"]
        self.assertEqual(sorted(opened), sorted(c["id"] for c in self.store.contracts))


if __name__ == "__main__":
    unittest.main()
