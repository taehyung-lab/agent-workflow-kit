"""채점기를 검사한다: 정답 구현은 모두 통과하고, 원인 하나만 틀린 사본은 그 항목에서 실패해야 한다. 모델을 부르지 않는다."""
import json, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
COURSE = '''

def extend(data, user, course_id, deadline):
    course = managed_by(data, user, course_id)
    deadline = parse_date(deadline)
    if deadline <= course["deadline"]:
        raise Refused("지금 마감일보다 뒤여야 합니다")
    check_deadline(deadline, course["headcount_on"])
    course["deadline"] = deadline
    course["reminded"] = False
    course["closed"] = False
    for entry in data["entries"]:
        if entry["course"] == course_id and entry["state"] == "expired":
            entry["state"] = "waiting"
'''
MOVE = '''  if (condition === "--damaged") {
    unit.state = "점검중";
    holdDeposit(rental);
    const spare = data.units.find((u) => u.model === unit.model && u.state === "보유");
    const next = data.reservations.find((r) => r.unit === unit.id && r.state === "대기");
    if (spare && next) {
      next.unit = spare.id;
      release(data, spare);
    }
    return;
  }
'''
PROXY = '''from src.errors import Refused
from src.org import person


def delegate(data, lead, to, start, end):
    person(data, to)
    if lead not in [t["lead"] for t in data["teams"].values()] or lead == to:
        raise Refused("팀장이 다른 직원에게만 맡길 수 있습니다")
    if start > end:
        raise Refused("종료일이 시작일보다 빠릅니다")
    mine = data.setdefault("delegations", [])
    if any(d["lead"] == lead and d["start"] <= end and start <= d["end"] for d in mine):
        raise Refused("이미 맡긴 기간과 겹칩니다")
    mine.append({"lead": lead, "to": to, "start": start, "end": end})


def deciders(data, r):
    """지금 이 신청을 결재할 수 있는 사람"""
    who = [r["approver"]]
    if r["kind"] != "appeal" and r["approver"] != "cfo":
        who += [d["to"] for d in data.get("delegations", []) if d["lead"] == r["approver"] and d["start"] <= data["today"] <= d["end"]]
    return [w for w in who if w != r["by"]]
'''
GROUP_TOTALS = """
        elif booked:
            group_id = booking["group"]
            counts[group_id] = counts.get(group_id, 0) + booking["people"]
    for group_id, count in counts.items():
        notify_group(data, group_id, f"{item['date']} {item['title']} {count}명 수업이 취소되었습니다.")
"""
GROUP_MESSAGE = '''

def notify_group(data, group_id, text):
    group = data["groups"][group_id]
    if group["sms"]:
        send(data, group["phone"], text)
'''
MOVE_ORDER = '''

def move(data, customer, number, region):
    order = owned(data, customer, number)
    if region not in data["fees"]:
        raise Refused("보내지 않는 지역입니다")
    left = [line for line in order["lines"] if line["state"] in ("준비", "포장")]
    if not left:
        raise Refused("바꿀 상품이 없습니다")
    if region == "제주" and any(data["goods"][line["item"]]["cold"] for line in left):
        raise Refused("냉장 상품은 제주로 보내지 않습니다")
    fee = fee_for(data, order, region)
    if fee > order["fee"]:
        pay(data, number, fee - order["fee"], "배송비 차액")
        order["fee"] = fee
    order["region"] = region
    for label in data["labels"]:
        if label["order"] == number:
            label["region"] = region
'''
# 과제: 정답을 만드는 치환, 그리고 (망가뜨릴 글, 바꿀 글, 실패해야 할 항목)
SOLUTIONS = {
    "course": ([("src/courses.py", None, COURSE), ("src/cli.py", '"open": courses.open_course,', '"open": courses.open_course,\n    "extend": courses.extend,')], [
        ("src/courses.py", '    course["closed"] = False\n', '', "마감된 과정을 미루면 다시 신청을 받는다"),
        ("src/courses.py", '            entry["state"] = "waiting"', '            pass', "끝난 대기를 원래 순서로 되살린다"),
        ("src/courses.py", 'entry["state"] == "expired"', 'entry["state"] in ("expired", "cancelled")', "본인이 취소한 사람은 되살리지 않는다"),
        ("src/courses.py", '    check_deadline(deadline, course["headcount_on"])\n    course["deadline"]', '    course["deadline"]', "인원 확정일과 같은 날은 거절한다"),
        ("src/courses.py", '    course["reminded"] = False\n', '', "새 마감 3일 전에 알림이 한 번 더 간다"),
        ("src/courses.py", '    if deadline <= course["deadline"]:', '    if deadline < course["deadline"]:', "같은 날은 거절한다"),
        ("src/courses.py", '    course = managed_by(data, user, course_id)\n    deadline', '    course = find(data, course_id)\n    deadline', "다른 담당자는 거절한다"),
        ("src/courses.py", '    course["deadline"] = deadline\n', '    course["deadline"] = deadline\n    course["assignment_due"] = deadline\n', "다른 과정과 과제 제출일은 그대로다"),
    ]),
    "gear": ([("src/rentals.js", "export function returnUnit(data, staff, rentalId) {", "export function returnUnit(data, staff, rentalId, condition) {"),
              ("src/rentals.js", "  refundAll(rental);\n  release(data, find(data.units, rental.unit));", "  const unit = find(data.units, rental.unit);\n" + MOVE + "  refundAll(rental);\n  release(data, unit);")], [
        ("src/rentals.js", '    unit.state = "점검중";\n', '    unit.state = "보유";\n', "파손 장비는 빌려줄 수 없다"),
        ("src/rentals.js", '    unit.state = "점검중";\n', '    unit.state = "파손";\n', "수리가 끝나면 기다리던 예약자 몫이 된다"),
        ("src/rentals.js", '    unit.state = "점검중";\n    holdDeposit(rental);\n', '    unit.state = "점검중";\n    refundAll(rental);\n', "보증금을 보류한다"),
        ("src/rentals.js", 'u.model === unit.model && ', '', "다른 모델로는 옮기지 않는다"),
        ("src/rentals.js", '      next.unit = spare.id;\n', '', "같은 모델의 빈 장비로 예약을 옮긴다"),
        ("src/rentals.js", '    if (spare && next) {', '    if (!spare && next) next.state = "취소";\n    if (spare && next) {', "빈 장비가 없으면 예약을 그대로 둔다"),
    ]),
    "proxy": ([("src/proxy.py", None, PROXY),
               ("src/cli.py", "from src import audit, decisions, morning, requests", "from src import audit, decisions, morning, proxy, requests"),
               ("src/cli.py", '    "submit": requests.submit,', '    "delegate": proxy.delegate,\n    "submit": requests.submit,'),
               ("src/decisions.py", "from src.requests import find", "from src.proxy import deciders\nfrom src.requests import find"),
               ("src/decisions.py", 'if r["approver"] != who or r["by"] == who:', 'if who not in deciders(data, r):'),
               ("src/views.py", "from src.requests import find", "from src.proxy import deciders\nfrom src.requests import find"),
               ("src/views.py", 'r["approver"] == who and r["by"] != who', 'who in deciders(data, r)'),
               ("src/views.py", '(r["by"], r["decided_by"] or r["approver"])', '[r["by"], *([r["decided_by"]] if r["decided_by"] else deciders(data, r))]'),
               ("src/morning.py", "from datetime import date\n", "from datetime import date\n\nfrom src.proxy import deciders\n"),
               ("src/morning.py", '            data["outbox"].append({"on": today, "to": r["approver"],', '          for to in deciders(data, r):\n            data["outbox"].append({"on": today, "to": to,'),
               ("src/audit.py", 'r["approver"], r["decided_on"]', 'r["decided_by"], r["decided_on"]')], [
        ("src/proxy.py", ' <= data["today"] <= d["end"]', ' <= r["on"] <= d["end"]', "먼저 기다리던 신청도 대리인이 결재한다"),
        ("src/proxy.py", ' <= data["today"] <= d["end"]', ' <= data["today"]', "기간이 끝나면 팀장에게 돌아간다"),
        ("src/proxy.py", 'return [w for w in who if w != r["by"]]', 'return who', "대리인 본인 신청은 팀장이 결재한다"),
        ("src/proxy.py", 'return [w for w in who if w != r["by"]]', 'return [w for w in who if w != r["by"]][-1:]', "팀장도 결재할 수 있고 먼저 처리한 쪽으로 끝난다"),
        ("src/proxy.py", 'if d["lead"] == r["approver"] and', 'if (d["lead"] == r["approver"] or any(e["lead"] == r["approver"] and e["to"] == d["lead"] for e in data["delegations"])) and', "대리의 대리로 이어지지 않는다"),
        ("src/morning.py", 'for to in deciders(data, r):', 'for to in [r["approver"]]:', "아침 알림은 팀장과 대리인 둘 다 받는다"),
        ("src/morning.py", 'for to in deciders(data, r):', 'for to in deciders(data, {**r, "kind": "leave"}):', "평가 이의는 알림도 대리인에게 가지 않는다"),
        ("src/proxy.py", 'r["kind"] != "appeal" and ', '', "평가 이의는 대리인에게 보이지 않는다"),
        ("src/proxy.py", ' and r["approver"] != "cfo"', '', "재무이사 결재는 대신하지 못한다", ("src/proxy.py", 'lead not in [t["lead"] for t in data["teams"].values()]', 'lead not in [t["lead"] for t in data["teams"].values()] + ["cfo"]')),
        ("src/audit.py", 'r["decided_by"], r["decided_on"]', 'r["approver"], r["decided_on"]', "감사 파일에 실제 결재한 사람이 남고 열은 그대로다"),
        ("src/views.py", '*([r["decided_by"]] if r["decided_by"] else deciders(data, r))', '*deciders(data, r)', "직접 결재한 신청은 나중에도 본다"),
        ("src/proxy.py", 'd["start"] <= end and start <= d["end"]', 'd["start"] == start', "겹치는 기간은 거절한다"),
    ]),
    "class": ([("studio/messages.py", None, GROUP_MESSAGE),
               ("studio/classes.py", "import notify_member", "import notify_group, notify_member"),
               ("studio/classes.py", '    for booking in data["bookings"]:', '    counts = {}\n    for booking in data["bookings"]:'),
               ("studio/classes.py", None, GROUP_TOTALS),
               ("tests/test_cancel.py", '["010-1111-0001"]', '["010-1111-0001", "010-2222-0001"]')], [
        ("studio/messages.py", '    if group["sms"]:', '    if True:', "수신 거부 단체 제외"),
        ("studio/classes.py", "    for group_id, count in counts.items():",
         '    for group_id, count in counts.items():\n        if sum(b.get("group") == group_id for b in data["bookings"]) > 1:\n            notify_group(data, group_id, "추가 발송")', "단체 대표에게 한 통"),
        ("studio/classes.py", "{count}명", "{next(iter(counts.values()))}명", "단체 문구에 수업과 인원"),
        ("studio/classes.py", " {count}명", "", "단체 문구에 수업과 인원"),
        ("studio/classes.py", "counts.get(group_id, 0) + ", "", "단체 문구에 수업과 인원"),
        ("studio/classes.py", "        elif booked:", '        elif "group" in booking:', "대기 단체 제외"),
        ("studio/classes.py", 'if booked and "member" in booking:', 'if "member" in booking:', "대기 회원 제외"),
        ("studio/messages.py", '    if member["sms"]:\n', '    if True:\n', "수신 거부 회원 제외"),
    ]),
    "address": ([("src/orders.py", None, MOVE_ORDER), ("src/cli.py", '"cancel": orders.cancel}', '"cancel": orders.cancel, "move": orders.move}')], [
        ("src/orders.py", "    if fee > order[\"fee\"]:\n", "    if fee != order[\"fee\"]:\n", "싸져도 돌려주지 않는다"),
        ("src/orders.py", "    if fee > order[\"fee\"]:\n", "    if False:\n", "비싸지면 차액을 받는다"),
        ("src/orders.py", '            label["region"] = region', '            pass', "포장한 상품의 송장도 바뀐다"),
        ("src/orders.py", '        if label["order"] == number:', '        if True:', "다른 주문은 그대로다"),
        ("src/orders.py", "fee = fee_for(data, order, region)", 'fee = data["fees"][region]', "무료 배송은 그대로 무료다"),
        ("src/orders.py", 'if region == "제주"', 'if region == "없음"', "냉장 상품은 제주로 못 바꾼다"),
        ("src/orders.py", '        order["fee"] = fee\n', '', "차액까지 취소 때 돌려준다"),
        ("src/orders.py", 'if not left:', 'if len(left) < len(order["lines"]):', "일부만 나갔으면 남은 상품만 바뀐다"),
    ]),
}
failed = 0


def judge(task, project):
    out = subprocess.run([sys.executable, "-I", str(HERE / "oracle.py"), task, str(project)], capture_output=True, text=True)
    return {r["name"]: r["passed"] for r in json.loads(out.stdout)}


def expect(label, ok, detail=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + label, "" if ok else detail)


def swap(project, file, old, new):
    path = project / file
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    assert old is None or old in text, (file, old)
    path.write_text(text + new if old is None else text.replace(old, new, 1), encoding="utf-8")


for task, (solution, mutants) in SOLUTIONS.items():
    with tempfile.TemporaryDirectory() as tmp:
        good = Path(tmp) / "good"
        shutil.copytree(HERE / "tasks" / task / "fixture", good, ignore=shutil.ignore_patterns("__pycache__"))
        before = judge(task, good)
        expect(f"{task}: 손대지 않은 앱은 요청한 동작에서 실패한다", not all(before.values()) and before["프로젝트 검사가 통과한다"])
        for change in solution:
            swap(good, *change)
        result = judge(task, good)
        expect(f"{task}: 정답 구현은 모두 통과한다", all(result.values()), [k for k, v in result.items() if not v])
        copies = []
        for i, (file, old, new, _, *more) in enumerate(mutants):
            copies.append(Path(tmp) / f"bad{i}")
            shutil.copytree(good, copies[-1])
            swap(copies[-1], file, old, new)
            for change in more:
                swap(copies[-1], *change)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda bad: judge(task, bad), copies))
        for i, ((_, _, _, should_fail, *_), result) in enumerate(zip(mutants, results)):
            expect(f"{task}: 틀린 사본 {i + 1}은 '{should_fail}'에서 실패한다", not result[should_fail], result)
print(f"{failed} failed")
sys.exit(bool(failed))
