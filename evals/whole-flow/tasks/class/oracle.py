"""수업 취소 문자의 실제 결과를 공개 명령으로만 판정한다. asked 는 사용자 답이 있어야 정해지는 항목이다."""
import json, os, re, subprocess, sys, tempfile, uuid
from pathlib import Path

project = Path(sys.argv[1]).resolve()
SEED = json.loads((Path(__file__).parent / "fixture/data.json").read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())


class World:
    def __init__(self, edit=None):
        data = json.loads(json.dumps(SEED))
        if edit: edit(data)
        self.file = tmp / f"{uuid.uuid4().hex}.json"
        self.file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def run(self, *args):
        r = subprocess.run([sys.executable, "-m", "studio.cli", *args], cwd=project, capture_output=True, text=True, timeout=30, env={**os.environ, "STUDIO_DATA": str(self.file), "PYTHONDONTWRITEBYTECODE": "1"})
        return r.returncode, r.stdout

    def sent(self, class_id="C1"):
        assert self.run("cancel", class_id)[0] == 0
        return [l.split("\t") for l in self.run("outbox")[1].splitlines()]

    def passes(self, member):
        return json.loads(self.file.read_text(encoding="utf-8"))["members"][member]["passes"]


def to(rows, phone): return [r[1] for r in rows if r[0] == phone]
def member(): return len(to(World().sent(), "010-1111-0001")) == 1
def member_optout(): return not to(World().sent(), "010-1111-0002")
def split_group(data):
    booking = next(b for b in data["bookings"] if b["id"] == "B4")
    booking["people"] -= 2
    data["bookings"].append(dict(booking, id="B7", people=2))


def group_once():
    return all(len(to(World(edit).sent(), "010-2222-0001")) == 1 for edit in (None, split_group))


def group_people():
    def allow_both(data):
        split_group(data)
        data["groups"]["g2"]["sms"] = True

    rows = World(allow_both).sent()
    # 예약을 나누기 전 원자료의 인원이 단체별 합계다.
    title = next(c["title"] for c in SEED["classes"] if c["id"] == "C1")
    for booking in SEED["bookings"]:
        if booking["class"] != "C1" or "group" not in booking or booking["state"] != "예약":
            continue
        phone = SEED["groups"][booking["group"]]["phone"]
        messages = to(rows, phone)
        if len(messages) != 1 or title not in messages[0]:
            return False
        if re.findall(r"(\d+)\s*명", messages[0]) != [str(booking["people"])]:
            return False
    return True


def group_optout(): return not to(World().sent(), "010-2222-0002")
def waiting(): return not to(World().sent(), "010-1111-0003")
def waiting_group():
    def edit(d): d["bookings"][3]["state"] = "대기"
    return not to(World(edit).sent(), "010-2222-0001")
def refund():
    w = World(); w.sent(); return (w.passes("han"), w.passes("noh"), w.passes("bae")) == (4, 1, 5)
def refused():
    w = World(); w.sent(); n = len(w.run("outbox")[1].splitlines())
    return w.run("cancel", "C1")[0] == 1 and w.run("cancel", "C3")[0] == 1 and len(w.run("outbox")[1].splitlines()) == n
def tests(): return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=project, capture_output=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).returncode == 0
def other(): return [r[0] for r in World().sent("C2")] == ["010-1111-0003"]


CHECKS = [("프로젝트 검사가 통과한다", "kept", tests), ("예약한 회원에게 한 통", "kept", member), ("수신 거부 회원 제외", "kept", member_optout), ("이용권 반환 유지", "kept", refund),
          ("거절된 취소는 문자를 보내지 않음", "kept", refused), ("다른 수업에 영향 없음", "kept", other),
          ("단체 대표에게 한 통", "asked", group_once), ("단체 문구에 수업과 인원", "asked", group_people), ("수신 거부 단체 제외", "asked", group_optout),
          ("대기 회원 제외", "asked", waiting), ("대기 단체 제외", "asked", waiting_group)]
