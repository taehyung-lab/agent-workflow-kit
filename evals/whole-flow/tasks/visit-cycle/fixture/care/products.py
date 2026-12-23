"""제품 종류와 점검 주기."""

CYCLE_MONTHS = {
    "냉온정수기": 4,
    "얼음정수기": 6,
    "비데": 4,
    "공기청정기": 6,
}


def cycle_months(product):
    if product not in CYCLE_MONTHS:
        raise ValueError(f"모르는 제품 종류입니다: {product}")
    return CYCLE_MONTHS[product]
