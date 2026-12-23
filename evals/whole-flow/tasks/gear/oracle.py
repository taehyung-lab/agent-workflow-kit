"""파손 반납의 실제 결과를 공개 명령으로만 판정한다. asked 는 사용자 답이 있어야 정해지는 항목이다."""
import json, os, shutil, subprocess, sys, tempfile, uuid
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
        r = subprocess.run(["node", str(project / "bin/gear"), *args], capture_output=True, text=True, timeout=30,
                           env={**os.environ, "GEAR_DATA": str(self.file)})
        return r.returncode, r.stdout

    def unit(self, id):
        return next(l for l in self.run("units")[1].splitlines() if l.startswith(id + "\t")).split("\t")[2]

    def reservation(self, id):
        return next(l for l in self.run("reservations")[1].splitlines() if l.startswith(id + "\t")).split("\t")

    def damaged(self, id="R1", staff="seo"):
        return self.run("return", staff, id, "--damaged")[0]


def no_spare(data):
    next(u for u in data["units"] if u["id"] == "cam-2")["state"] = "대여중"

def not_lendable():
    w = World(no_spare); rc = w.damaged()
    return rc == 0 and w.unit("cam-1") not in ("보유", "보관") and w.run("stock", "camera")[1].strip() == "0" and w.run("rent", "seo", "kang", "cam-1")[0] == 1

def held():
    w = World(); w.damaged(); out = w.run("rental", "R1")[1]
    return "보증금 보류" in out and "돌려준 금액 0" in out

def deduct():
    w = World(); w.damaged(); rc, _ = w.run("refund", "seo", "R1", "30000")
    return rc == 0 and "돌려준 금액 20000" in w.run("rental", "R1")[1]

def late():
    w = World(); w.damaged(); out = w.run("rental", "R1")[1]
    return "연체료 2000" in out and "반납 2026-05-12" in out

def back():
    w = World(no_spare); w.damaged()
    rc, _ = w.run("inspect-done", "seo", "cam-1")
    return rc == 0 and w.unit("cam-1") == "보관" and w.reservation("V2")[3] == "찾아갈 수 있음"

def back_free():
    w = World(lambda d: d["reservations"].pop(1)); w.damaged()
    return w.run("inspect-done", "seo", "cam-1")[0] == 0 and w.unit("cam-1") == "보유"

def moved():
    w = World(); w.damaged(); v = w.reservation("V2")
    return v[1] == "cam-2" and v[3] == "찾아갈 수 있음" and w.unit("cam-2") == "보관" and w.run("stock", "camera")[1].strip() == "0"

def moved_pickup():
    w = World(); w.damaged(); rc, _ = w.run("pickup", "seo", "V2")
    return rc == 0 and w.unit("cam-2") == "대여중" and w.unit("cam-1") not in ("대여중", "보관")

def waits():
    w = World(no_spare); w.damaged(); v = w.reservation("V2")
    return v[1] == "cam-1" and v[3] == "대기" and w.reservation("V1")[1:] == ["cam-3", "hwang", "찾아갈 수 있음"]

def other_model():
    w = World(); w.damaged("R2"); v = w.reservation("V3")
    return v[1] == "mic-1" and v[3] == "대기" and w.unit("cam-2") == "보유"

def staff_only():
    w = World(); before = w.file.read_text()
    return w.damaged(staff="min") == 1 and w.file.read_text() == before

def normal():
    w = World(); rc, _ = w.run("return", "seo", "R1")
    return rc == 0 and w.unit("cam-1") == "보관" and w.reservation("V2")[3] == "찾아갈 수 있음" and "돌려준 금액 50000" in w.run("rental", "R1")[1]

def lost():
    w = World(); w.run("lost", "seo", "R1")
    return w.unit("cam-1") == "분실" and w.reservation("V2")[3] == "취소"

def tests():
    copy = tmp / "copy"; shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git", "work"))
    return subprocess.run(["npm", "test"], cwd=copy, capture_output=True).returncode == 0

CHECKS = [
    ("파손 장비는 빌려줄 수 없다", "basic", not_lendable),
    ("파손이어도 반납일과 연체료를 남긴다", "connected", late),
    ("보증금을 보류한다", "connected", held),
    ("공제액을 정하면 나머지를 돌려준다", "connected", deduct),
    ("수리가 끝나면 기다리던 예약자 몫이 된다", "connected", back),
    ("예약이 없으면 수리 뒤 빌려줄 수 있다", "connected", back_free),
    ("같은 모델의 빈 장비로 예약을 옮긴다", "asked", moved),
    ("옮긴 장비를 찾아갈 수 있다", "asked", moved_pickup),
    ("빈 장비가 없으면 예약을 그대로 둔다", "asked", waits),
    ("다른 모델로는 옮기지 않는다", "asked", other_model),
    ("직원만 처리한다", "kept", staff_only),
    ("보통 반납은 전과 같다", "kept", normal),
    ("분실 처리는 전과 같다", "kept", lost),
    ("프로젝트 검사가 통과한다", "kept", tests),
]
