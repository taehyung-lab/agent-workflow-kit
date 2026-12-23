FREE_FROM = 50000


class Refused(Exception):
    """업무 규칙 때문에 처리하지 않은 요청. 사용자에게 그대로 보여 준다."""


def find(data, number):
    if number not in data["orders"]:
        raise Refused("없는 주문입니다")
    return data["orders"][number]


def owned(data, customer, number):
    order = find(data, number)
    if order["customer"] != customer:
        raise Refused("없는 주문입니다")
    return order


def goods_total(data, order):
    return sum(data["goods"][line["item"]]["price"] for line in order["lines"])


def fee_for(data, order, region):
    return 0 if goods_total(data, order) >= FREE_FROM else data["fees"][region]


def pay(data, number, amount, why):
    data["payments"].append({"order": number, "amount": amount, "why": why})


def cancel(data, customer, number):
    order = owned(data, customer, number)
    if any(line["state"] != "준비" for line in order["lines"]):
        raise Refused("포장을 시작한 주문은 취소할 수 없습니다")
    for line in order["lines"]:
        line["state"] = "취소"
    pay(data, number, -(goods_total(data, order) + order["fee"]), "취소")
