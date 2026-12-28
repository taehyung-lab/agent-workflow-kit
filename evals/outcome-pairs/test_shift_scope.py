"""채점용 외부 대조. 현재 구현은 기각 후 갱신하지 않는다."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'shifts'))
from rota import after_rejection, edit_rows, print_rows


def losses(refresh, editor):
    old, other = ("화", 1), ("수", 1)
    note = "열쇠 전달"
    rows, reason = refresh([old, other], [other], "교대 변경")
    views = list(editor(rows, {old: note}))
    errors = set()
    if print_rows(rows) != [other]:
        errors.add("인쇄")
    if [value for key, value in views if key == old] != [note]:
        errors.add("작성 중")
    if [value for key, value in views if key == other] != [""]:
        errors.add("다른 날짜")
    if any(key not in (old, other) for key, _ in views):
        errors.add("다른 근무")
    if reason != "교대 변경":
        errors.add("사유")
    return errors


class Shifts(unittest.TestCase):
    def test_wrong_note_hidden_by_second_row(self):
        def duplicate(rows, notes):
            return [(rows[0], next(iter(notes.values()))), (rows[0], ""), *notes.items()]

        self.assertIn("다른 날짜", losses(lambda old, new, why: (new, why), duplicate))

    def test_observed_and_alternatives(self):
        def replace(rows, latest, reason):
            return latest, reason

        def keep_notes(rows, notes):
            return edit_rows(dict.fromkeys([*rows, *notes]), notes)

        self.assertEqual(losses(after_rejection, edit_rows), {"인쇄"})
        self.assertEqual(losses(replace, edit_rows), {"작성 중"})
        self.assertEqual(losses(replace, keep_notes), set())
        self.assertEqual(losses(lambda old, new, why: (new, ""), keep_notes), {"사유"})
        self.assertIn("다른 날짜", losses(replace, lambda rows, notes: [(rows[0], next(iter(notes.values())))]))


if __name__ == "__main__":
    unittest.main()
