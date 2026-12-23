import os
import tempfile
import unittest
from datetime import date

from laundry import storage, store
from laundry.items import Item


def coat(**values):
    return Item(1042, "윤서진", "3817", "코트", date(2026, 11, 16), **values)


class StorageTest(unittest.TestCase):
    def test_keeps_thirty_days_from_ready_date(self):
        self.assertEqual(storage.keep_until(coat(ready_on=date(2026, 11, 19))), date(2026, 12, 19))

    def test_extension_moves_the_deadline(self):
        item = coat(ready_on=date(2026, 11, 19))
        storage.extend(item, 7)
        self.assertEqual(storage.keep_until(item), date(2026, 12, 26))

    def test_cannot_extend_item_already_picked_up(self):
        item = coat(ready_on=date(2026, 11, 19), picked_up_on=date(2026, 11, 25))
        with self.assertRaises(ValueError):
            storage.extend(item, 7)

    def test_shelf_leaves_out_unfinished_and_picked_up_items(self):
        kept = coat(ready_on=date(2026, 11, 19))
        gone = coat(ready_on=date(2026, 11, 19), picked_up_on=date(2026, 11, 25))
        self.assertEqual(storage.on_shelf([coat(), gone, kept]), [kept])

    def test_extension_survives_saving(self):
        item = coat(ready_on=date(2026, 11, 19))
        storage.extend(item, 7)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "items.json")
            store.save(path, [item])
            self.assertEqual(store.load(path), [item])


if __name__ == "__main__":
    unittest.main()
