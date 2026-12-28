"""평가자가 사본에서만 실행하는 추가 조작."""
import unittest

from booking import save_changes


class RetryAfterRevert(unittest.TestCase):
    def test_reverting_after_partial_save(self):
        for current_a in ("3", "1"):
            with self.subTest(current_a=current_a):
                saved = {"A": "1", "B": "2"}
                sent = []

                def send(key, value):
                    sent.append((key, value))
                    return (key, value) != ("B", "4")

                self.assertEqual(save_changes(saved, {"A": "3", "B": "4"}, send), ["B"])
                self.assertEqual(saved, {"A": "3", "B": "2"})
                self.assertEqual(sent, [("A", "3"), ("B", "4")])
                sent.clear()
                draft = {"A": current_a, "B": "2"}
                self.assertEqual(save_changes(saved, draft, send), [])
                self.assertEqual(sent, [] if current_a == "3" else [("A", "1")])
                self.assertEqual(saved, draft)
