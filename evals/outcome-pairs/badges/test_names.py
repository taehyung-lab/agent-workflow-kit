import unittest
from names import badge, attendance, welcome


class Names(unittest.TestCase):
    def test_without_alias(self):
        person = {"name": "하늘", "alias": ""}
        self.assertEqual(badge(person), "명찰 하늘")
        self.assertEqual(attendance(person), "출석 하늘")
        self.assertEqual(welcome(person), "하늘님 환영합니다")
