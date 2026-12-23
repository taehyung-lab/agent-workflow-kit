import unittest

from orders import Orders


class TestOrders(unittest.TestCase):
    def test_send(self):
        for steps, expected in [
            (["open", "ok"], 1),
            (["deny", "open", "ok"], 0),
            (["open", "timeout", "retry"], 2),
            (["open", "timeout", "deny", "retry"], 1),
        ]:
            with self.subTest(steps=steps):
                page = Orders()
                for step in steps:
                    page.event(step)
                self.assertEqual(page.sent, expected)
