"""품목 요금."""

PRICES = {
    "셔츠": 2500,
    "바지": 4000,
    "정장 상의": 6000,
    "코트": 13000,
    "이불": 18000,
}
LEATHER_RATE = 3


def price(kind, leather=False):
    if kind not in PRICES:
        raise ValueError(f"품목표에 없는 옷입니다: {kind}")
    return PRICES[kind] * (LEATHER_RATE if leather else 1)
