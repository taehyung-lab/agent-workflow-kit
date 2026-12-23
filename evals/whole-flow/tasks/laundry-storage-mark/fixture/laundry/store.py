"""기록 파일 읽기와 쓰기."""

import json
import os
from dataclasses import asdict
from datetime import date

from laundry.items import Item

DATE_FIELDS = ("received_on", "ready_on", "picked_up_on")


def load(path):
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    for row in rows:
        for name in DATE_FIELDS:
            if row.get(name):
                row[name] = date.fromisoformat(row[name])
    return [Item(**row) for row in rows]


def save(path, items):
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump([asdict(i) for i in items], f, ensure_ascii=False, indent=2, default=str)
    os.replace(temporary, path)
