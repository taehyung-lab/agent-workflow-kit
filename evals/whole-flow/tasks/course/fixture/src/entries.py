from src.courses import Refused, find


def of(data, course_id, state):
    return [e for e in data["entries"] if e["course"] == course_id and e["state"] == state]


def apply(data, user, course_id):
    course = find(data, course_id)
    if user not in data["users"]:
        raise Refused("없는 사번입니다")
    if course["closed"]:
        raise Refused("신청이 마감되었습니다")
    if any(e["user"] == user for s in ("confirmed", "waiting") for e in of(data, course_id, s)):
        raise Refused("이미 신청했습니다")
    state = "confirmed" if len(of(data, course_id, "confirmed")) < course["capacity"] else "waiting"
    data["entries"].append({"course": course_id, "user": user, "state": state})
    return state


def cancel(data, user, course_id):
    course = find(data, course_id)
    if course["headcount_sent"]:
        raise Refused("시설팀에 인원을 보낸 뒤에는 취소할 수 없습니다")
    mine = [e for s in ("confirmed", "waiting") for e in of(data, course_id, s) if e["user"] == user]
    if not mine:
        raise Refused("신청 내역이 없습니다")
    was = mine[0]["state"]
    mine[0]["state"] = "cancelled"
    if was == "confirmed":
        promote(data, course_id)


def promote(data, course_id):
    waiting = of(data, course_id, "waiting")
    if waiting:
        waiting[0]["state"] = "confirmed"
        notify(data, waiting[0]["user"], course_id, "대기 중이던 신청이 확정되었습니다")


def notify(data, to, course_id, text):
    data["outbox"].append({"on": data["today"], "to": to, "course": course_id, "text": text})
