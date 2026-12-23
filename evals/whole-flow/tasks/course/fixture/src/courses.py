from datetime import date


class Refused(Exception):
    """업무 규칙 때문에 처리하지 않은 요청. 사용자에게 그대로 보여 준다."""


def parse_date(text):
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise Refused(f"날짜는 2026-03-06 처럼 적어 주세요: {text}")


def find(data, course_id):
    if course_id not in data["courses"]:
        raise Refused(f"없는 과정입니다: {course_id}")
    return data["courses"][course_id]


def managed_by(data, user, course_id):
    course = find(data, course_id)
    if course["manager"] != user:
        raise Refused("과정 담당자만 바꿀 수 있습니다")
    return course


def check_deadline(deadline, headcount_on):
    if deadline >= headcount_on:
        raise Refused(f"신청 마감일은 인원 확정일({headcount_on})보다 앞선 날이어야 합니다")


def open_course(data, user, course_id, title, capacity, deadline, headcount_on):
    if data["users"].get(user, {}).get("role") != "manager":
        raise Refused("담당자만 과정을 열 수 있습니다")
    if course_id in data["courses"]:
        raise Refused("이미 있는 과정입니다")
    deadline, headcount_on = parse_date(deadline), parse_date(headcount_on)
    check_deadline(deadline, headcount_on)
    data["courses"][course_id] = {
        "title": title, "manager": user, "capacity": int(capacity), "deadline": deadline,
        "headcount_on": headcount_on, "assignment_due": None,
        "closed": False, "reminded": False, "headcount_sent": False,
    }


def change_assignment_due(data, user, course_id, due):
    course = managed_by(data, user, course_id)
    course["assignment_due"] = parse_date(due)
