from datetime import date, timedelta

from src.entries import notify, of


def run(data, today):
    data["today"] = today
    for course_id, course in data["courses"].items():
        remind(data, course_id, course)
        close(data, course_id, course)
        send_headcount(data, course_id, course)


def remind(data, course_id, course):
    first = (date.fromisoformat(course["deadline"]) - timedelta(days=3)).isoformat()
    if course["reminded"] or not first <= data["today"] <= course["deadline"]:
        return
    course["reminded"] = True
    for state in ("confirmed", "waiting"):
        for entry in of(data, course_id, state):
            notify(data, entry["user"], course_id, f"신청 마감일은 {course['deadline']}입니다")


def close(data, course_id, course):
    if course["closed"] or data["today"] <= course["deadline"]:
        return
    course["closed"] = True
    for entry in of(data, course_id, "waiting"):
        entry["state"] = "expired"
        notify(data, entry["user"], course_id, "신청이 마감되어 대기가 끝났습니다")


def send_headcount(data, course_id, course):
    if course["headcount_sent"] or data["today"] < course["headcount_on"]:
        return
    course["headcount_sent"] = True
    notify(data, "facility", course_id, f"확정 인원 {len(of(data, course_id, 'confirmed'))}명")
