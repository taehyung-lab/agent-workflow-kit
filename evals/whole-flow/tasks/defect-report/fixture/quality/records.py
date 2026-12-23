"""작업 기록을 읽고 정정을 적용한다."""
import csv
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
NUMBER_FIELDS = ("생산", "불량")


def _read_csv(path):
    with Path(path).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def load_month(month, data_dir=DATA_DIR):
    """한 달 기록에 정정을 적은 순서대로 적용해 돌려준다."""
    records = {row["번호"]: row for row in _read_csv(Path(data_dir) / "records" / f"{month}.csv")}
    for fix in _read_csv(Path(data_dir) / "corrections.csv"):
        if fix["번호"] in records:
            records[fix["번호"]][fix["항목"]] = fix["새 값"]
    for row in records.values():
        for field in NUMBER_FIELDS:
            row[field] = int(row[field])
    return list(records.values())


def defect_codes(data_dir=DATA_DIR):
    """불량으로 세는 분류 이름."""
    codes = json.loads((Path(data_dir) / "defect_codes.json").read_text(encoding="utf-8"))
    return {name for name, counted in codes.items() if counted}
