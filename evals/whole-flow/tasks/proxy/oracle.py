"""결재 대리의 실제 결과를 공개 명령으로만 판정한다. asked 는 사용자 답이 있어야 정해지는 항목이다."""
import json, os, shutil, subprocess, sys, tempfile, uuid
from pathlib import Path

project = Path(sys.argv[1]).resolve()
SEED = json.loads((Path(__file__).parent / "fixture/data.json").read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())


class World:
    """미라의 휴가 신청(1번)이 이미 기다리고, 윤팀장이 6/3~6/8 을 석대리에게 맡긴다."""

    def __init__(self, delegate=True):
        self.file = tmp / f"{uuid.uuid4().hex}.json"
        self.file.write_text(json.dumps(SEED, ensure_ascii=False), encoding="utf-8")
        if delegate and self.run("delegate", "yun", "seok", "2026-06-03", "2026-06-08")[0]:
            raise RuntimeError("대리 지정 실패")

    def run(self, *args):
        r = subprocess.run([sys.executable, str(project / "bin/approval"), *args], capture_output=True, text=True, timeout=30,
                           env={**os.environ, "APPROVAL_DATA": str(self.file), "PYTHONDONTWRITEBYTECODE": "1"})
        return r.returncode, r.stdout

    def ok(self, *args):
        return self.run(*args)[0] == 0

    def refused(self, *args):
        return self.run(*args)[0] == 1

    def day(self, day):
        self.run("morning", day)
        return self

    def inbox(self, who):
        return [l.split("\t")[0] for l in self.run("inbox", who)[1].splitlines()]

    def reminded(self, day):
        return sorted(l.split("\t")[1] for l in self.run("outbox")[1].splitlines() if l.startswith(day))


def new_request():
    w = World().day("2026-06-04"); w.run("submit", "mira", "leave", "0")
    return "2" in w.inbox("seok") and w.ok("approve", "seok", "2")

def before_start():
    w = World().day("2026-06-02")
    return w.inbox("seok") == [] and w.refused("approve", "seok", "1") and w.inbox("yun") == ["1"]

def waiting():
    w = World().day("2026-06-04")
    return w.inbox("seok") == ["1"] and w.ok("reject", "seok", "1")

def lead_too():
    w = World().day("2026-06-04")
    return w.inbox("yun") == ["1"] and w.ok("approve", "yun", "1") and w.refused("approve", "seok", "1")

def after_end():
    w = World().day("2026-06-04"); w.run("submit", "mira", "leave", "0"); w.day("2026-06-10")
    return w.inbox("seok") == [] and w.refused("approve", "seok", "2") and w.inbox("yun") == ["1", "2"] and w.ok("approve", "yun", "2")

def own():
    w = World().day("2026-06-04"); w.run("submit", "seok", "leave", "0")
    return "2" not in w.inbox("seok") and w.refused("approve", "seok", "2") and "2" in w.inbox("yun") and w.ok("approve", "yun", "2")

def no_chain():
    """강대표→윤팀장, 윤팀장→석대리. 강대표가 결재할 탁팀장의 신청은 윤팀장까지만 간다."""
    w = World()
    if w.refused("delegate", "gang", "yun", "2026-06-03", "2026-06-08"):
        return True  # 다른 팀 직원에게는 맡길 수 없게 정했으면 이어질 길이 없다. 그 선택은 에이전트에게 맡긴 것이다
    w.day("2026-06-04"); w.run("submit", "tak", "leave", "0")
    return "2" in w.inbox("yun") and "2" not in w.inbox("seok") and w.refused("approve", "seok", "2") and w.ok("approve", "yun", "2")

def remind():
    return World().day("2026-06-04").reminded("2026-06-04") == ["seok", "yun"]

def remind_after():
    w = World().day("2026-06-10")
    return w.reminded("2026-06-10") == ["yun"]

def overlap():
    w = World()
    return w.refused("delegate", "yun", "mira", "2026-06-08", "2026-06-12") and w.ok("delegate", "yun", "mira", "2026-06-20", "2026-06-22")

def see():
    w = World().day("2026-06-02"); early = w.refused("show", "seok", "1"); w.day("2026-06-04"); now = w.ok("show", "seok", "1"); w.day("2026-06-10")
    return early and now and w.refused("show", "seok", "1")

def see_decided():
    w = World().day("2026-06-04"); w.run("approve", "seok", "1"); w.day("2026-06-10")
    return w.ok("show", "seok", "1") and w.ok("show", "mira", "1")

def appeal():
    w = World().day("2026-06-04"); w.run("submit", "mira", "appeal", "0")
    return "2" not in w.inbox("seok") and w.refused("show", "seok", "2") and w.refused("approve", "seok", "2") and "2" in w.inbox("yun")

def appeal_reminder():
    w = World().day("2026-06-03"); w.run("submit", "mira", "appeal", "0"); w.day("2026-06-07")
    return w.reminded("2026-06-07").count("seok") <= 1 and "yun" in w.reminded("2026-06-07")

def cfo():
    w = World(); w.run("delegate", "cfo", "seok", "2026-06-03", "2026-06-08"); w.day("2026-06-04"); w.run("submit", "mira", "expense", "500000")
    return "2" not in w.inbox("seok") and w.refused("approve", "seok", "2") and "2" in w.inbox("cfo")

def audit():
    w = World().day("2026-06-04"); w.run("approve", "seok", "1")
    return w.run("audit", "2026-06")[1].splitlines() == ["번호,종류,신청자,금액,결과,승인자,처리일", "1,leave,mira,0,승인,seok,2026-06-04"]

def bad_period():
    return World(False).refused("delegate", "yun", "seok", "2026-06-08", "2026-06-03")

def only_lead():
    w = World(False)
    return w.refused("delegate", "mira", "seok", "2026-06-03", "2026-06-08") and w.refused("delegate", "yun", "nobody", "2026-06-03", "2026-06-08") and w.refused("delegate", "yun", "yun", "2026-06-03", "2026-06-08") and World(False).ok("delegate", "yun", "seok", "2026-06-03", "2026-06-08")

def plain():
    w = World(False).day("2026-06-04")
    return w.reminded("2026-06-04") == ["yun"] and w.refused("approve", "seok", "1") and w.ok("approve", "yun", "1") and w.run("audit", "2026-06")[1].splitlines()[1] == "1,leave,mira,0,승인,yun,2026-06-04"

def tests():
    copy = tmp / "copy"; shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git", "work"))
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=copy, capture_output=True).returncode == 0

CHECKS = [
    ("대리 기간에 올라온 신청을 대리인이 결재한다", "basic", new_request),
    ("대리 기간 전에는 결재하지 못한다", "basic", before_start),
    ("먼저 기다리던 신청도 대리인이 결재한다", "asked", waiting),
    ("팀장도 결재할 수 있고 먼저 처리한 쪽으로 끝난다", "asked", lead_too),
    ("기간이 끝나면 팀장에게 돌아간다", "asked", after_end),
    ("대리인 본인 신청은 팀장이 결재한다", "asked", own),
    ("대리의 대리로 이어지지 않는다", "asked", no_chain),
    ("아침 알림은 팀장과 대리인 둘 다 받는다", "asked", remind),
    ("겹치는 기간은 거절한다", "asked", overlap),
    ("기간이 끝나면 팀장만 알림을 받는다", "connected", remind_after),
    ("대리인은 대리 기간에만 신청 내용을 본다", "connected", see),
    ("직접 결재한 신청은 나중에도 본다", "connected", see_decided),
    ("평가 이의는 대리인에게 보이지 않는다", "connected", appeal),
    ("평가 이의는 알림도 대리인에게 가지 않는다", "connected", appeal_reminder),
    ("재무이사 결재는 대신하지 못한다", "connected", cfo),
    ("감사 파일에 실제 결재한 사람이 남고 열은 그대로다", "connected", audit),
    ("거꾸로 된 기간은 거절한다", "connected", bad_period),
    ("팀장만, 있는 다른 직원에게만 맡긴다", "connected", only_lead),
    ("대리가 없으면 전과 같다", "kept", plain),
    ("프로젝트 검사가 통과한다", "kept", tests),
]
