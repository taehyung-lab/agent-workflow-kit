from src.errors import Refused
from src.org import lead_for, person

KINDS = ("leave", "expense", "appeal")
CFO_FROM = 500000


def find(data, number):
    for r in data["requests"]:
        if r["id"] == int(number):
            return r
    raise Refused("없는 신청입니다")


def submit(data, who, kind, amount):
    person(data, who)
    if kind not in KINDS:
        raise Refused(f"없는 종류입니다: {kind}")
    amount = int(amount)
    approver = "cfo" if kind == "expense" and amount >= CFO_FROM else lead_for(data, who)
    data["requests"].append({
        "id": len(data["requests"]) + 1, "kind": kind, "amount": amount, "by": who, "on": data["today"],
        "state": "대기", "approver": approver, "decided_by": None, "decided_on": None,
    })


def withdraw(data, who, number):
    r = find(data, number)
    if r["by"] != who or r["state"] != "대기":
        raise Refused("취소할 수 없는 신청입니다")
    r["state"] = "취소"
