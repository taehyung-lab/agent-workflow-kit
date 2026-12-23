"""완성된 세탁물의 보관."""

from datetime import timedelta

FREE_DAYS = 30


def on_shelf(items):
    kept = [i for i in items if i.ready_on is not None and i.picked_up_on is None]
    return sorted(kept, key=lambda i: i.number)


def keep_until(item):
    return item.ready_on + timedelta(days=FREE_DAYS + item.extended_days)


def extend(item, days):
    if days <= 0:
        raise ValueError("연장 일수는 1일 이상이어야 합니다.")
    if item.ready_on is None or item.picked_up_on is not None:
        raise ValueError("보관 중인 세탁물이 아닙니다.")
    item.extended_days += days
