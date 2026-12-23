from src.errors import Refused
from src.requests import find


def line(r):
    return f"{r['id']}\t{r['kind']}\t{r['by']}\t{r['amount']}\t{r['state']}"


def inbox(data, who):
    return [line(r) for r in data["requests"] if r["state"] == "대기" and r["approver"] == who and r["by"] != who]


def show(data, who, number):
    r = find(data, number)
    if who not in (r["by"], r["decided_by"] or r["approver"]):
        raise Refused("없는 신청입니다")
    return [line(r)]


def outbox(data):
    return [f"{m['on']}\t{m['to']}\t{m['text']}" for m in data["outbox"]]
