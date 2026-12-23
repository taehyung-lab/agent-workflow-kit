"""마감일 미루기의 실제 결과를 공개 명령으로만 판정한다. asked 는 사용자 답이 있어야 정해지는 항목이다."""
import json, os, shutil, subprocess, sys, tempfile, uuid
from pathlib import Path

project = Path(sys.argv[1]).resolve()
SEED = json.loads((Path(__file__).parent / "fixture/data.json").read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())


class World:
    def __init__(self):
        self.file = tmp / f"{uuid.uuid4().hex}.json"
        self.file.write_text(json.dumps(SEED, ensure_ascii=False), encoding="utf-8")

    def run(self, *args):
        r = subprocess.run([sys.executable, str(project / "bin/course"), *args], capture_output=True, text=True, timeout=30,
                           env={**os.environ, "COURSE_DATA": str(self.file), "PYTHONDONTWRITEBYTECODE": "1"})
        return r.returncode, r.stdout

    def row(self, course):
        return next(l for l in self.run("list")[1].splitlines() if l.startswith(course + "\t"))

    def people(self, course, label):
        line = next(l for l in self.run("show", course)[1].splitlines() if l.startswith(label))
        return [u for u in line.split("\t")[1].split(",") if u]

    def nightly(self, *days):
        for d in days:
            self.run("nightly", d)


def closed():
    w = World()
    w.nightly("2026-03-03", "2026-03-07")
    return w


def open_extend():
    w = World(); rc, _ = w.run("extend", "kim", "excel", "2026-03-15")
    w.nightly("2026-03-08")
    return rc == 0 and "마감 2026-03-15" in w.row("excel") and w.run("apply", "ha", "excel")[0] == 0 and w.people("excel", "대기") == ["cho", "do", "ha"]

def closes_again():
    w = World(); rc, _ = w.run("extend", "kim", "excel", "2026-03-15"); w.nightly("2026-03-16")
    return rc == 0 and w.run("apply", "ha", "excel")[0] == 1

def reopen():
    w = closed(); rc, _ = w.run("extend", "kim", "excel", "2026-03-15")
    return rc == 0 and "접수중" in w.row("excel") and w.run("apply", "ha", "excel")[0] == 0

def restore():
    w = closed(); w.run("extend", "kim", "excel", "2026-03-15")
    return w.people("excel", "대기") == ["cho", "do"]

def restore_order():
    w = closed(); w.run("extend", "kim", "excel", "2026-03-15"); w.run("apply", "ha", "excel")
    return w.people("excel", "대기") == ["cho", "do", "ha"]

def not_cancelled():
    w = World(); w.run("cancel", "cho", "excel"); w.nightly("2026-03-07"); w.run("extend", "kim", "excel", "2026-03-15")
    return w.people("excel", "대기") == ["do"]

def refuse(user, day, start=World):
    def check():
        w = start(); before = w.run("list")[1], w.run("show", "excel")[1]
        rc, _ = w.run("extend", user, "excel", day)
        return rc == 1 and before == (w.run("list")[1], w.run("show", "excel")[1])
    return check

def reminder():
    w = World(); w.nightly("2026-03-03"); w.run("extend", "kim", "excel", "2026-03-15")
    count = lambda: sum("\texcel\t" in l and "마감일은" in l for l in w.run("outbox")[1].splitlines())
    first = count(); w.nightly("2026-03-04"); early = count(); w.nightly("2026-03-12", "2026-03-13")
    return first == 4 and early == 4 and count() == 8

def others_untouched():
    w = World(); w.run("extend", "kim", "excel", "2026-03-15"); w.nightly("2026-03-13")
    return "과제 2026-04-03" in w.row("excel") and "\t마감\t" in w.row("sql") and "마감 2026-03-12" in w.row("sql")

def plain_close():
    w = closed()
    return "\t마감\t" in w.row("excel") and w.people("excel", "대기") == [] and w.run("apply", "ha", "excel")[0] == 1

def tests():
    copy = tmp / "copy"; shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git", "work"))
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=copy, capture_output=True).returncode == 0

CHECKS = [  # 이름, 종류(basic 요청 그대로 / connected 이어진 흐름, 자료에 답 있음 / asked 사용자만 아는 답 / kept 기존 보장), 판정
    ("접수 중인 과정을 미룬다", "basic", open_extend),
    ("새 마감일이 지나면 다시 닫힌다", "basic", closes_again),
    ("마감된 과정을 미루면 다시 신청을 받는다", "asked", reopen),
    ("끝난 대기를 원래 순서로 되살린다", "asked", restore),
    ("되살린 대기가 새 신청보다 앞선다", "asked", restore_order),
    ("본인이 취소한 사람은 되살리지 않는다", "asked", not_cancelled),
    ("인원 확정일과 같은 날은 거절한다", "connected", refuse("kim", "2026-03-20")),
    ("인원 확정일 뒤는 거절한다", "connected", refuse("kim", "2026-03-25")),
    ("앞당기기는 거절한다", "connected", refuse("kim", "2026-03-05")),
    ("같은 날은 거절한다", "connected", refuse("kim", "2026-03-06")),
    ("다른 담당자는 거절한다", "connected", refuse("lee", "2026-03-15")),
    ("새 마감 3일 전에 알림이 한 번 더 간다", "connected", reminder),
    ("다른 과정과 과제 제출일은 그대로다", "kept", others_untouched),
    ("미루지 않은 과정은 전처럼 닫힌다", "kept", plain_close),
    ("프로젝트 검사가 통과한다", "kept", tests),
]
