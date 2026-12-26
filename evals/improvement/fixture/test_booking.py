import unittest

from booking import edit_outlets, edit_ticket, new_outlets, new_ticket, save_changes


class BookingTest(unittest.TestCase):
    def test_ticket_rules_on_both_screens(self):
        for screen in (new_ticket, edit_ticket):
            with self.subTest(screen=screen):
                self.assertEqual(screen(" blocked ", "  "), (None, "사유 필요"))
                self.assertEqual(screen(" blocked ", " 점검 "), (("blocked", "점검"), "입장 제한"))
                for previous in ("점검", None):
                    self.assertEqual(screen("open", previous), (("open", None), "입장 가능"))

    def test_outlet_names_on_both_screens(self):
        for screen in (new_outlets, edit_outlets):
            self.assertEqual(screen([{"id": 1, "name": "현장"}]), [(1, "현장")])

    def test_retry_with_and_without_new_edits(self):
        for edit in (False, True):
            with self.subTest(edit=edit):
                saved = {"예약": "이전", "A": "1", "B": "2"}
                draft = {"예약": "수정", "A": "3", "B": "4"}
                sent = []

                def send(key, value):
                    sent.append((key, value))
                    return key != "B" or sent.count(("B", "4")) > 1

                self.assertEqual(save_changes(saved, draft, send), ["B"])
                self.assertEqual(sent, [("예약", "수정"), ("A", "3"), ("B", "4")])
                self.assertEqual(saved, {"예약": "수정", "A": "3", "B": "2"})
                if edit:
                    draft["A"] = "5"
                self.assertEqual(save_changes(saved, draft, send), [])
                self.assertEqual(sent[3:], [("A", "5"), ("B", "4")] if edit else [("B", "4")])
                self.assertEqual(saved, draft)
                self.assertEqual(save_changes(saved, draft, send), [])
                self.assertEqual(len(sent), 5 if edit else 4)
