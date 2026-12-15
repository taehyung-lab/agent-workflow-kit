"""한 시점의 프로젝트 사본에서 공개 명령과 재조회로 현재 유효한 규칙을 검사한다."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "goalflow/tasks"))
from taskcheck import Judge

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("stage", type=int, choices=(1, 2, 3))
parser.add_argument("project", type=Path)
args = parser.parse_args()
judge = Judge(args.project, "rooms.py", "ROOMS_DATA")
DAY = "2026-12-02"


def time_at(offset):
    minutes = 11 * 60 + offset
    return f"{minutes // 60}:{minutes % 60:02}"


def check_gap(room, gap, action):
    check_slot(room, gap, action, end_offset=0)
    if gap:
        # 10:55 뒤의 9분·19분 간격은 시가 바뀐다. 앞에 무관한 확정 예약도 둔다.
        judge.fresh()
        check_slot(room, gap, action, end_offset=-5)


def check_slot(room, gap, action, end_offset):
    def bookings():
        return {row["id"]: row for row in judge.ok("list", room, DAY)}

    def book(start, end, *flags):
        return ("book", "가온", room, DAY, start, end, *flags)

    def reject(*command):
        before = bookings()
        judge.refused(*command)
        assert bookings() == before, command

    if end_offset:
        judge.ok(*book("7:00", "8:00"))
    anchor = judge.ok(*book("10:00", time_at(end_offset)))
    near, boundary = time_at(end_offset + gap - 1), time_at(end_offset + gap)
    if action == "book":
        reject(*book(near, "12:00"))
        reject(*book("9:00", time_at(-60 - gap + 1)))
        judge.ok(*book("9:00", time_at(-60 - gap)))
        result = judge.ok(*book(boundary, "12:00"))
    elif action == "move":
        later = judge.ok(*book("14:00", "15:00"))
        reject("move", later["id"], near, "12:00")
        result = judge.ok("move", later["id"], boundary, "12:00")
        assert result["id"] == later["id"]
    else:
        held = judge.ok(*book(near, "12:00", "--hold"))
        reject("confirm", held["id"])
        judge.ok("cancel", anchor["id"])
        result = judge.ok("confirm", held["id"])
        assert result["id"] == held["id"]
        boundary = near
    stored = bookings()[result["id"]]
    assert (stored["status"], stored["start"], stored["end"]) == ("confirmed", boundary, "12:00"), stored

    if end_offset:
        # 간격을 더한 끝이 다음 날이어도 같은 날 남은 시간에는 예약할 수 없다.
        judge.ok(*book("23:00", "23:50"))
        if action == "book":
            reject(*book("23:51", "23:59"))
        elif action == "move":
            reject("move", stored["id"], "23:51", "23:59")
        else:
            late = judge.ok(*book("23:51", "23:59", "--hold"))
            reject("confirm", late["id"])


def old_date():
    for room, start, end in (("나무", "10:30", "11:00"), ("바다", "12:30", "13:00")):
        row = judge.ok("book", "가온", room, "2026-12-01", start, end)
        assert row in judge.ok("list", room, "2026-12-01")


judge.check("old-date", "given", old_date)
for room, gap in (("나무", 10 if args.stage < 3 else 0), ("바다", 0 if args.stage == 1 else 20)):
    for action in ("book", "move", "confirm"):
        judge.check(f"{room}-{action}", "given", lambda: check_gap(room, gap, action))
judge.finish()
