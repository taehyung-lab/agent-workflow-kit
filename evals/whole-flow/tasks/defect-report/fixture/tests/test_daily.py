import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from quality.daily import daily_report
from quality.records import defect_codes, load_month


class DailyReportTest(unittest.TestCase):
    def test_라인별로_생산과_불량을_더한다(self):
        self.assertEqual(daily_report("2026-12-18"), {
            "A": {"생산": 520, "불량": 9}, "B": {"생산": 480, "불량": 0}, "C": {"생산": 450, "불량": 12},
        })

    def test_시험_생산은_뺀다(self):
        self.assertNotIn("B", daily_report("2026-12-14"))

    def test_정정한_수량을_쓴다(self):
        rows = {row["번호"]: row for row in load_month("2026-11")}
        self.assertEqual(rows["1104"]["불량"], 21)

    def test_분류표에서_뺀_분류는_불량으로_세지_않는다(self):
        self.assertNotIn("미세 흠집", defect_codes())
        self.assertIn("재작업", defect_codes())


if __name__ == "__main__":
    unittest.main()
