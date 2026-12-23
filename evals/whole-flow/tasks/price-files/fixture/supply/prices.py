"""거래처별 단가를 읽는다."""
import csv
from pathlib import Path

PRICE_DIR = Path(__file__).resolve().parent.parent / "data" / "prices"


def load_prices(customer, price_dir=PRICE_DIR):
    path = Path(price_dir) / f"{customer}.csv"
    if not path.exists():
        raise ValueError(f"단가 파일이 없는 거래처입니다: {customer}")
    with path.open(encoding="utf-8", newline="") as file:
        return {row["품목"]: {"단위": row["단위"], "단가": int(row["단가"])} for row in csv.DictReader(file)}


def customers(price_dir=PRICE_DIR):
    return sorted(path.stem for path in Path(price_dir).glob("*.csv"))
