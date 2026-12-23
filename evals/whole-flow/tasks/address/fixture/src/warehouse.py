from src.orders import Refused, find


def picked(data, number, item, state):
    lines = [line for line in find(data, number)["lines"] if line["state"] == state and item in (None, line["item"])]
    if not lines:
        raise Refused(f"{state} 상태의 상품이 없습니다")
    return lines


def pack(data, number, item=None):
    order = find(data, number)
    for line in picked(data, number, item, "준비"):
        line["state"] = "포장"
        data["labels"].append({"order": number, "item": line["item"], "region": order["region"]})


def ship(data, number, item=None):
    for line in picked(data, number, item, "포장"):
        line["state"] = "출고"
        label = next(l for l in data["labels"] if l["order"] == number and l["item"] == line["item"])
        line["sent_to"] = label["region"]
        data["labels"].remove(label)
