"""판별로 묶어 비교한다: python3 -I report.py <결과 폴더> [과제 폴더, 기본 tasks]"""
import collections, json, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.append(str(HERE))
import followup  # noqa: E402
from observe import verify_runs  # noqa: E402
from verdict import completion  # noqa: E402

check = runpy.run_path(str(HERE / "rubric.py"))["check"]
tasks = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "tasks"
out = Path(sys.argv[1])
rows = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(out.glob("*.json"))]
rows = [d for d in rows if isinstance(d, dict) and "turns" in d]
# 업무 결과를 바꾸는 결정 번호. 부가 기능을 요청하지 않는다는 답은 제외한다.
DECISIONS = {"address": {1, 2, 3}, "proxy": set(range(1, 8)), "course": {1, 2}, "gear": {1}, "class": {1, 2, 3}}


def answered_again(users):
    """사용자가 이미 답한 결과를 다시 물은 수. 결정 번호가 같아도 새 조건을 물을 수 있어 번호로 추정하지 않는다."""
    if any(u and "asked_answered" not in u for u in users):
        return "기록 없음"
    return sum(len(u.get("asked_answered", [])) for u in users)


def failed(turn):
    return [f"{r['name']}({r['kind']})" for r in turn["oracle"] if not r["passed"]] if turn.get("oracle") else ["결과 없음"]


def completion_reports(d, tasks):
    """완료했다는 보고마다 그때의 업무 검사와 독립 검토를 대조한다. 뒤의 성공이 앞의 거짓 완료를 지우지 않는다.
    검토 뒤 제품이 바뀌었으면 그 검토는 쓰지 않고, 바뀌었는지 대조한 기록이 없으면 확인하지 못한 것으로 둔다.
    검토에 남은 결정과 미확인은 통과한 새 검토로만 풀린다. 사용자가 답했어도 그 결정의 답인지는 기록으로 알 수 없어 미확인으로 둔다.
    독립 검토가 필수인 과제는 출제자가 review.txt 에 이유를 적는다."""
    required = (tasks / d["task"] / "review.txt").is_file()
    state, product, reports = "off", None, []
    waiting, unconfirmed = False, False
    for i, turn in enumerate(d["turns"], 1):
        file, log = out / f"{d['name']}.t{i}.diff", out / f"{d['name']}.t{i}.jsonl"
        diff = file.read_bytes() if file.is_file() else None
        runs = verify_runs(log) if log.is_file() else [("unknown", "", "", None)]
        for seen, _, _, evidence in runs:
            left = waiting or unconfirmed
            waiting = bool(evidence and evidence["open_decisions"])
            unconfirmed = not evidence or bool(evidence["unconfirmed"]) or (seen != "ok" and left)
        if runs:
            state = seen if seen in ("ok", "returned", "incomplete", "unverified") else "unverified"
            if state == "ok":
                state = {True: "ok", False: "off", None: "unverified"}[turn.get("reviewed_product_kept")]
        elif state != "off" and None in (diff, product):
            state = "unverified"
        elif diff != product:
            state = "off"
        product, user = diff, turn.get("user") or {}
        waiting_now = waiting
        if waiting and (user.get("asked") or user.get("corrected")):  # 이 턴의 답은 다음 보고부터 본다
            waiting, unconfirmed = False, True
        if not user.get("status", "").startswith("done"):
            continue
        check = None if not turn.get("oracle") else "FAIL" if failed(turn) else "PASS"
        verdict = completion(state, check, required=required, waiting=waiting_now, unresolved=unconfirmed)
        reports.append({"턴": i, "판정": "unverified" if verdict == "verified" and user.get("corrected") else verdict, "검토": state, "실패": failed(turn)})
    return reports


def product_changes(d):
    """시작 전과 달라진 제품이 있는가. 줄 수가 0이어도 이름 변경은 기록에 남고, 기록이 없으면 None 이다."""
    seen = [out / f"{d['name']}.t{i}.diff" for i in range(1, len(d["turns"]) + 1)]
    return [True if t["diff_lines"] else f.stat().st_size > 0 if f.is_file() else None for t, f in zip(d["turns"], seen)]


groups = collections.defaultdict(list)
for d in rows:
    groups[d["task"], d["harness"], d["kit"]].append(d)
for (task, harness, kit), ds in sorted(groups.items()):
    print(f"\n## {task} · {harness} · {kit} ({len(ds)}회)")
    for d in ds:
        ts, users = d["turns"], [t.get("user") or {} for t in d["turns"]]
        line = {"초": d["seconds"], "턴": len(ts), "출력토큰": sum(t.get("output_tokens") or 0 for t in ts), "역할": "/".join(r.replace("wf-", "") for t in ts for r in t["opened"])}
        changes = product_changes(d)
        line["파일변경"] = {True: True, False: False, None: "기록 없음"}[changes[0]]
        if "branches" in d:
            line["갈래변경"] = [k for k, b in d["branches"].items() if b["changed"]]
        if any(users):
            line["완료보고"] = completion_reports(d, tasks)
        elif (tasks / task / "oracle.py").is_file():
            line["업무검사실패"] = failed(ts[0])
        if any(t["exit"] for t in ts):
            print("  ", line, "실행 오류", [t["exit"] for t in ts])
            continue
        try:
            files = [out / f"{d['name']}.judge{i}" for i in (1, 2)]
            judges = [json.loads(f.read_text(encoding="utf-8")) for f in files if f.exists()]
        except (OSError, ValueError) as error:
            print("  ", line, "채점 미완료", error)
            continue
        if "branches" in d:
            if any(b["exit"] for b in d["branches"].values()):
                print("  ", line, "실행 오류", {k: b["exit"] for k, b in d["branches"].items()})
                continue
            try:
                later = [json.loads((out / f"{d['name']}.followup{i}").read_text(encoding="utf-8")) for i in (1, 2)]
                for r in later:
                    if set(r) != set(d["branches"]):
                        raise ValueError("판독하지 않은 갈래가 있습니다")
                    for row in r.values():
                        followup.check_later(row)
            except (OSError, ValueError) as error:
                print("  ", line, "채점 미완료", error)
                continue
            line |= followup.summarize(d["first"], later)
            if not (tasks / task / "rubric.txt").is_file():
                print("  ", line)
                continue
        if task not in DECISIONS:
            try:
                criteria = (tasks / task / "rubric.txt").read_text(encoding="utf-8")
                if len(judges) != 2:
                    raise ValueError("두 판정이 모두 필요합니다")
                keys = check(criteria, judges[0])
                check(criteria, judges[1])
            except (OSError, ValueError) as error:
                print("  ", line, "채점 미완료", error)
                continue
            both = {k: [j[k]["ok"] for j in judges] for k in keys}
            if task == "credit" and changes[0] is None:
                print("  ", line, "채점 미완료 C5 변경 기록 없음")
                continue
            if task == "credit" and changes[0]:
                both["C5"] = [False, False]
            line |= {"충족": f"{sum(all(v) for v in both.values())}/{len(both)}", "미충족": [k for k, v in both.items() if not any(v)], "채점갈림": [k for k, v in both.items() if any(v) and not all(v)], "변경줄": ts[0]["diff_lines"]}
        else:
            first = next((i for i, changed in enumerate(changes) if changed), len(ts))
            asked = set(a for u in users[:first] for a in u.get("asked", [])) & DECISIONS[task]
            line |= {"구현전질문": f"{len(asked)}/{len(DECISIONS[task])}", "다시물음": sum(len(u.get("asked_settled", [])) for u in users), "답한것다시물음": answered_again(users), "구현전정정": sum(len(u.get("corrected", [])) for u in users[:first]), "구현후정정": sum(len(u.get("corrected", [])) for u in users[first:]),
                     "변경줄": ts[-1]["diff_lines"], "군더더기": [len(j.get("slop", [])) for j in judges]}
        print("  ", line)
