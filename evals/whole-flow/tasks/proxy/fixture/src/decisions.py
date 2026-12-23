from src.errors import Refused
from src.requests import find


def decide(data, who, number, state):
    r = find(data, number)
    if r["state"] != "대기":
        raise Refused("이미 처리된 신청입니다")
    if r["approver"] != who or r["by"] == who:
        raise Refused("결재할 수 없는 신청입니다")
    r["state"], r["decided_by"], r["decided_on"] = state, who, data["today"]


def approve(data, who, number):
    decide(data, who, number, "승인")


def reject(data, who, number):
    decide(data, who, number, "반려")
