"""한 달 입금을 후원자와 맞춘다."""
import csv
from pathlib import Path


def read_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        row["amount"] = int(row["amount"])
    return rows


def match_deposits(deposits, donors):
    """(자동으로 맞은 입금, 담당자가 확인할 입금)을 돌려준다."""
    matched, to_check = [], []
    for deposit in deposits:
        found = [
            donor for donor in donors
            if donor["name"] == deposit["sender"] and donor["amount"] == deposit["amount"]
        ]
        if len(found) == 1:
            matched.append({
                "deposit_id": deposit["deposit_id"],
                "donor_id": found[0]["donor_id"],
                "amount": deposit["amount"],
            })
        else:
            to_check.append(deposit)
    return matched, to_check
