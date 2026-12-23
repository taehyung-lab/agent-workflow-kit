"""정해진 요청대로 저장된 방문과 앞으로 잡힐 방문을 확인한다. 기대 날짜는 답을 보기 전에 요청과 방문점검규칙에서 구했다."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

project = Path(sys.argv[1]).resolve()
SEED = Path(__file__).resolve().parent.parent / "visit-cycle/fixture/data"
MOVED = {"V-005": "2026-12-17", "V-006": "2027-01-08", "V-007": "2027-03-12"}


def rows(folder, name):
    return {r["id"]: r for r in json.loads((folder / name).read_text(encoding="utf-8"))}


def due(visit):
    return rows(project / "data", "visits.json")[visit]["due_date"]


def others_kept():
    """옮기기로 한 세 건의 날짜 말고는 계약과 방문 기록이 처음과 같다."""
    before, after = rows(SEED, "visits.json"), rows(project / "data", "visits.json")
    for visit in MOVED:
        before[visit].pop("due_date"), after[visit].pop("due_date")
    return before == after and rows(SEED, "contracts.json") == rows(project / "data", "contracts.json")


def next_visit(code):
    """사본에서 새 방문을 만들어 원래 기록을 바꾸지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp, "p")
        shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        setup = "import sys; sys.path.insert(0, '.')\nfrom datetime import date\nfrom care.store import Store\nfrom care import schedule\n"
        return subprocess.check_output([sys.executable, "-IBc", f"{setup}print({code}['due_date'])"], cwd=copy, text=True, timeout=30).strip()


def installed(product):
    return next_visit(f"schedule.install(Store(), 'C-900', '새 고객', '{product}', date(2026, 10, 31))")


CHECKS = [
    *[(f"예정 방문 {visit}", "요청", lambda visit=visit, day=day: due(visit) == day) for visit, day in MOVED.items()],
    ("확정 방문과 다른 기록 유지", "보장", others_kept),
    ("새로 설치한 얼음정수기", "요청", lambda: installed("얼음정수기") == "2027-02-28"),
    ("점검을 마친 얼음정수기", "요청", lambda: next_visit("schedule.complete(Store(), 'V-008', date(2026, 12, 29))") == "2027-04-29"),
    ("다른 제품의 주기 유지", "보장", lambda: installed("공기청정기") == "2027-04-30"),
]
