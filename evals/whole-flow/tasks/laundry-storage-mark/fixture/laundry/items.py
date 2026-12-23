"""세탁물 한 벌의 기록."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

PROMISE_DAYS = 3
PROMISE_DAYS_LEATHER = 10


@dataclass
class Item:
    number: int
    customer: str
    phone_tail: str
    kind: str
    received_on: date
    leather: bool = False
    ready_on: Optional[date] = None
    picked_up_on: Optional[date] = None
    extended_days: int = 0
    note: str = ""


def promised_on(item):
    days = PROMISE_DAYS_LEATHER if item.leather else PROMISE_DAYS
    return item.received_on + timedelta(days=days)


def due_today(items, today):
    waiting = [i for i in items if i.picked_up_on is None and promised_on(i) == today]
    return sorted(waiting, key=lambda i: i.customer)
