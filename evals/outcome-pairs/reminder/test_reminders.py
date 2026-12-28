import unittest
from reminders import choose


class Reminders(unittest.TestCase):
    def test_regular(self):
        self.assertEqual(choose(660, 'regular', None, True), 630)
