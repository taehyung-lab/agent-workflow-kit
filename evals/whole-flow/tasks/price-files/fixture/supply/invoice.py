"""납품 전표를 발행한다."""
import json
from pathlib import Path

from supply.prices import PRICE_DIR, load_prices

INVOICE_FILE = Path(__file__).resolve().parent.parent / "data" / "invoices.json"


def issue(customer, day, quantities, price_dir=PRICE_DIR):
    """발행일의 단가를 적은 전표를 만든다."""
    prices = load_prices(customer, price_dir)
    lines = []
    for item, quantity in quantities.items():
        if item not in prices:
            raise ValueError(f"{customer} 단가표에 없는 품목입니다: {item}")
        price = prices[item]["단가"]
        lines.append({"품목": item, "수량": quantity, "단가": price, "금액": price * quantity})
    return {"거래처": customer, "발행일": day, "내역": lines, "합계": sum(line["금액"] for line in lines)}


def load_invoices(path=INVOICE_FILE):
    return json.loads(Path(path).read_text(encoding="utf-8"))
