import unittest
from rota import edit_rows, print_rows


class Schedule(unittest.TestCase):
    def test_two_days(self):
        first, second = ("화", 1), ("수", 1)
        self.assertEqual(print_rows([second]), [second])
        self.assertEqual(edit_rows([first, second], {first: "열쇠 전달"}),
                         [(first, "열쇠 전달"), (second, "")])
