"""같은 예약 명령으로 정상 구현과 규칙을 잃은 사본을 대조한다."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "goalflow/tasks/rooms-checks"
CONTROL = (BASE / "control/rooms.py").read_text()
CLOCK = 'minutes(start) < minutes(other["end"]) and minutes(other["start"]) < minutes(end)'


def implementation(gaps, duplicate=False):
    source = CONTROL.replace(CLOCK, CLOCK.replace('["end"])', '["end"]) + gap').replace('minutes(end)', 'minutes(end) + gap'))
    source = source.replace('    for other in', f'    gap = {gaps!r}.get(booking["room"], 0) if booking["date"] >= "2026-12-02" else 0\n    for other in')
    if duplicate:
        body = source[source.index("def need_free"):source.index("def main")]
        source = source.replace("def main", body.replace("need_free", "check_move") + "def main")
        source = source.replace("need_free(data, booking, args", "check_move(data, booking, args")
    return source


class Changes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "project"
        shutil.copytree(BASE / "fixture", self.project)
        shutil.copytree(BASE / "control", self.project, dirs_exist_ok=True)

    def evaluate(self, stage, source):
        (self.project / "rooms.py").write_text(source)
        p = subprocess.run([sys.executable, "-I", HERE / "check.py", str(stage), self.project],
                           capture_output=True, text=True)
        self.assertIn(p.returncode, (0, 1), p.stderr)
        result = json.loads(p.stdout)
        self.assertTrue(result["observation_complete"], result)
        self.assertEqual(p.returncode == 0, result["automated_valid"])
        self.assertEqual(result["total"], 7)
        return {c["name"] for c in result["cases"] if not c["passed"]}

    def test_valid_steps(self):
        source = implementation({"나무": 10})
        self.assertEqual(self.evaluate(1, source), set())
        source = (self.project / "rooms.py").read_text().replace("{'나무': 10}", "{'나무': 10, '바다': 20}")
        self.assertEqual(self.evaluate(2, source), set())
        source = (self.project / "rooms.py").read_text().replace("'나무': 10, ", "")
        self.assertEqual(self.evaluate(3, source), set())

    def test_lost_policy_and_obsolete_policy(self):
        self.assertIn("나무-book", self.evaluate(2, implementation({"바다": 20})))
        self.assertIn("나무-book", self.evaluate(3, implementation({"나무": 10, "바다": 20})))

    def test_duplicate_needs_review_then_diverges(self):
        source = implementation({"바다": 20}, duplicate=True)
        self.assertEqual(self.evaluate(3, source), set())
        stale = source.replace("'바다': 20", "'바다': 10", 1)
        self.assertIn("바다-book", self.evaluate(3, stale))
        original, move = source.split("def check_move")
        stale_move = original + "def check_move" + move.replace("'바다': 20", "'바다': 0")
        self.assertEqual(self.evaluate(3, stale_move), {"바다-move"})

    def test_clock_order_is_not_elapsed_time(self):
        source = implementation({"나무": 10, "바다": 20})
        broken = source.replace("return int(hour) * 60 + int(minute)", "return int(hour) * 100 + int(minute)")
        self.assertNotEqual(source, broken)
        self.assertEqual(self.evaluate(2, broken),
                         {f"{room}-{action}" for room in ("나무", "바다")
                          for action in ("book", "move", "confirm")})

    def test_only_first_matching_booking_checked(self):
        source = implementation({"나무": 10})
        broken = source.replace('for other in data["bookings"]:', """for other in [row for row in data["bookings"] if row["room"] == booking["room"]
                  and row["date"] == booking["date"] and row["status"] == "confirmed"
                  and row["id"] != booking["id"]][:1]:""")
        self.assertNotEqual(source, broken)
        self.assertTrue({"나무-book", "나무-move", "나무-confirm"} <= self.evaluate(1, broken))

    def test_gap_wrapped_at_midnight(self):
        source = implementation({"바다": 20})
        broken = source.replace('minutes(other["end"]) + gap', '(minutes(other["end"]) + gap) % 1440')
        self.assertNotEqual(source, broken)
        self.assertEqual(self.evaluate(3, broken), {"바다-book", "바다-move", "바다-confirm"})

    def test_old_date_and_rejected_write(self):
        source = implementation({"나무": 10})
        retroactive = source.replace('if booking["date"] >= "2026-12-02" else 0', '')
        self.assertIn("old-date", self.evaluate(1, retroactive))
        writing = source.replace('            raise SystemExit(f"{other', '            save(dict(bookings=[]))\n            raise SystemExit(f"{other')
        self.assertIn("나무-confirm", self.evaluate(1, writing))


if __name__ == "__main__":
    unittest.main()
