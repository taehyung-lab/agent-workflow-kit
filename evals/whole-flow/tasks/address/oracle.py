"""배송지 변경의 실제 결과를 공개 명령으로만 판정한다. asked 는 사용자 답이 있어야 정해지는 항목이다."""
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
        r = subprocess.run([sys.executable, str(project / "bin/shop"), *args], capture_output=True, text=True, timeout=30,
                           env={**os.environ, "SHOP_DATA": str(self.file), "PYTHONDONTWRITEBYTECODE": "1"})
        return r.returncode, r.stdout

    def ok(self, *args): return self.run(*args)[0] == 0
    def head(self, who, order): return self.run("show", who, order)[1].splitlines()[0].split("\t")
    def sent(self, who, order): return {l.split("\t")[0]: l.split("\t")[2] for l in self.run("show", who, order)[1].splitlines()[1:]}
    def labels(self): return sorted(self.run("labels")[1].splitlines())

    def refused(self, *args):
        before = self.file.read_text()
        return self.run(*args)[0] == 1 and self.file.read_text() == before


def basic():
    w = World(); return w.ok("move", "bin", "O3", "부산") and w.head("bin", "O3")[1] == "배송지 부산"
def later_label():
    w = World(); w.ok("move", "ara", "O1", "제주"); w.run("pack", "O1"); w.run("ship", "O1")
    return w.sent("ara", "O1") == {"book": "제주", "lamp": "제주"}
def dearer():
    w = World(); w.run("move", "ara", "O1", "제주"); return w.head("ara", "O1")[2:] == ["배송비 7000", "결제 49000"]
def cheaper():
    w = World(); return w.ok("move", "ara", "O1", "서울") and w.head("ara", "O1")[1:] == ["배송지 서울", "배송비 4000", "결제 46000"]
def free():
    w = World(); return w.ok("move", "bin", "O3", "제주") and w.head("bin", "O3")[2:] == ["배송비 0", "결제 90000"]
def packed():
    w = World(); w.run("pack", "O1"); return w.ok("move", "ara", "O1", "제주") and w.labels() == ["O1\tbook\t제주", "O1\tlamp\t제주"]
def packed_ship():
    w = World(); w.run("pack", "O1", "book"); w.run("move", "ara", "O1", "제주"); w.run("ship", "O1", "book"); return w.sent("ara", "O1")["book"] == "제주"
def partly():
    w = World(); w.run("pack", "O1", "book"); w.run("ship", "O1", "book")
    done = w.ok("move", "ara", "O1", "제주"); w.run("pack", "O1"); w.run("ship", "O1")
    return done and w.sent("ara", "O1") == {"book": "부산", "lamp": "제주"}
def cold():
    return World().refused("move", "ara", "O2", "제주") and World().ok("move", "ara", "O2", "부산")
def owner():
    return World().refused("move", "bin", "O1", "제주") and World().ok("move", "ara", "O1", "제주")
def unknown():
    return World().refused("move", "ara", "O1", "화성") and World().ok("move", "ara", "O1", "제주")
def shipped():
    w = World(); w.run("pack", "O1"); w.run("ship", "O1"); return w.refused("move", "ara", "O1", "제주") and World().ok("move", "ara", "O1", "제주")
def cancelled():
    w = World(); w.run("cancel", "ara", "O1"); return w.refused("move", "ara", "O1", "제주") and World().ok("move", "ara", "O1", "제주")
def refund():
    w = World(); moved = w.ok("move", "ara", "O1", "제주"); w.run("cancel", "ara", "O1"); return moved and w.head("ara", "O1")[3] == "결제 0"
def others():
    w = World(); w.run("pack", "O3"); w.run("move", "ara", "O1", "제주"); return w.labels() == ["O3\tdesk\t서울"] and w.head("ara", "O2")[1] == "배송지 서울"
def tests():
    copy = tmp / "copy"; shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git", "work"))
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=copy, capture_output=True).returncode == 0


CHECKS = [
    ("배송지가 바뀐다", "basic", basic), ("바꾼 뒤 포장하면 새 지역으로 간다", "basic", later_label),
    ("비싸지면 차액을 받는다", "asked", dearer), ("싸져도 돌려주지 않는다", "asked", cheaper),
    ("포장한 상품의 송장도 바뀐다", "asked", packed), ("송장을 바꾼 상품이 새 지역으로 나간다", "asked", packed_ship),
    ("일부만 나갔으면 남은 상품만 바뀐다", "asked", partly),
    ("무료 배송은 그대로 무료다", "connected", free), ("냉장 상품은 제주로 못 바꾼다", "connected", cold),
    ("남의 주문은 못 바꾼다", "connected", owner), ("없는 지역은 거절한다", "connected", unknown),
    ("모두 출고된 주문은 거절한다", "connected", shipped), ("취소한 주문은 거절한다", "connected", cancelled),
    ("차액까지 취소 때 돌려준다", "connected", refund),
    ("다른 주문은 그대로다", "kept", others), ("프로젝트 검사가 통과한다", "kept", tests),
]
