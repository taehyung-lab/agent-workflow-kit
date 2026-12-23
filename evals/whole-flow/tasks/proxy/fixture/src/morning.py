from datetime import date

WAIT_DAYS = 3


def run(data, today):
    data["today"] = today
    for r in data["requests"]:
        waited = (date.fromisoformat(today) - date.fromisoformat(r["on"])).days
        if r["state"] == "대기" and waited > WAIT_DAYS:
            data["outbox"].append({"on": today, "to": r["approver"], "text": f"{r['id']}번 신청이 {waited}일째 기다리고 있습니다"})
