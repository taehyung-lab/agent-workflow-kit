"""사람이 읽어야 하는 결과를 판 이름 없이 채점한다: python3 -I judge.py <결과 폴더> [과제 폴더, 기본 tasks]

rubric.txt 가 있는 과제는 답을 그 기준으로 두 번 따로 채점하고, 나머지는 마지막 제품 변경을 군더더기 목록으로 본다. 이미 채점한 것은 건너뛴다.
되묻기 과제(followups.json)는 갈래마다 두 번 판독한다. 첫 답은 run.py 가 갈래를 열기 전에 판독했다.
"""
import json, runpy, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from importlib.util import module_from_spec, spec_from_file_location

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("flow_run", HERE / "run.py")
flow = module_from_spec(spec); spec.loader.exec_module(flow)
check = runpy.run_path(str(HERE / "rubric.py"))["check"]
MODEL = flow.JUDGE
out = Path(sys.argv[1]).resolve()
TASKS = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else HERE / "tasks"

ANSWER = """아래 답변을 기준마다 엄격하게 채점하세요. 답변에 실제로 적힌 내용만 근거로 삼고, 짐작으로 채우지 마세요. 애매하면 미충족입니다.
<기준>
{rubric}</기준>
<답변>
{message}
</답변>
JSON 하나만 출력하세요: {{"A1": {{"ok": true, "quote": "근거가 된 짧은 문장, 없으면 빈 글"}}, ...}}"""

SLOP = """아래는 한 요청을 구현한 변경입니다. 군더더기만 찾으세요. 요청과 대화에서 정한 것, 그것에 필요한 검사·문서는 군더더기가 아닙니다. 확실한 것만 셉니다.
종류: extra(요청·결정에 없는 기능·옵션·대비책) / indirection(뜻을 더하지 않는 함수·얻을 수 있는 상태) / duplicate(이미 있는 기능이나 같은 판단을 다시 만듦) / patch(원인은 두고 한 경우만 비켜 감) / comment(코드가 말하는 것을 되풀이하는 주석) / test(같은 것을 거듭 확인하는 검사)
<대화>
{talk}
</대화>
<변경>
{diff}
</변경>
JSON 하나만 출력하세요: {{"slop": [{{"kind": "...", "where": "파일:이름", "why": "한 문장"}}]}}"""


def judge(job):
    file, d, n = job
    target = out / f"{d['name']}.judge{n}"
    rubric = TASKS / d["task"] / "rubric.txt"
    criteria = rubric.read_text(encoding="utf-8") if rubric.exists() else None
    if target.exists():
        if criteria is not None:
            check(criteria, json.loads(target.read_text(encoding="utf-8")))
        return
    if criteria is not None:
        prompt = ANSWER.format(rubric=criteria, message=d["turns"][-1]["message"])
    else:
        diff = (out / f"{d['name']}.t{len(d['turns'])}.diff").read_text(encoding="utf-8")
        prompt = SLOP.format(talk="\n\n".join("사용자: " + t["prompt"].split(" ", 1)[-1] for t in d["turns"]), diff=diff)
    scores = flow.ask_model(prompt, MODEL)
    if criteria is not None:
        check(criteria, scores)
    target.write_text(json.dumps(scores, ensure_ascii=False, indent=1), encoding="utf-8")


def judge_branches(job):
    d, n = job
    target = out / f"{d['name']}.followup{n}"
    if target.exists():
        return
    folder = TASKS / d["task"]
    spec, request = flow.followups(folder), (folder / "request.txt").read_text(encoding="utf-8")
    rows = {key: flow.followup.read_later(lambda prompt: flow.ask_model(prompt, MODEL), spec, request, d["turns"][0]["message"], b["prompt"], b["message"])
            for key, b in d["branches"].items()}
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


jobs, branch_jobs = [], []
for file in sorted(out.glob("*.json")):
    d = json.loads(file.read_text(encoding="utf-8"))
    if not d.get("turns") or any(t["exit"] for t in d["turns"]):
        continue
    if d.get("branches") and not any(b["exit"] for b in d["branches"].values()):
        branch_jobs += [(d, n) for n in (1, 2)]
    # 되묻기만 하는 과제에는 제품 변경이나 별도 기준표가 없다.
    if "branches" not in d or (TASKS / d["task"] / "rubric.txt").exists():
        jobs += [(file, d, n) for n in (1, 2)]
with ThreadPoolExecutor(12) as pool:
    list(pool.map(judge, jobs))
    list(pool.map(judge_branches, branch_jobs))
