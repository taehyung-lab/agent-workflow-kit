"""같은 요청에 대한 답들을 판 이름 없이 나란히 놓고 설계 평가와 전달 품질로 비교한다.

  python3 -I compare.py <결과 폴더> <과제 폴더> <판,판> <실제 답 폴더> <저장할 폴더>

실제 답 폴더의 <과제>-<하네스>.answer.txt 는 당시 실무에서 받은 답이다. 있으면 같은 자리에 함께 넣는다.
채점자는 Claude 와 Codex 둘이고, 답의 순서는 비교마다 섞는다.
"""
import hashlib, json, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("flow_run", HERE / "run.py")
flow = module_from_spec(spec); spec.loader.exec_module(flow)
AXES = {"question": "질문 품질: 답에 따라 결과가 갈리는 것만, 실제 예와 선택지별 결과로 물었는가. 이미 정해진 것을 묻거나, 물어야 할 것을 혼자 정했으면 낮다. 물을 것이 없는 분석 요청이면 결정할 것을 분명히 넘겼는지로 본다",
        "connected": "이어진 시나리오: 요청한 자리의 앞뒤(다른 화면·사람·저장 뒤·실패·다음 행동)가 어떻게 달라지는지 실제 흐름으로 이었는가",
        "missed": "문제 발견력: 사용자가 놓친 근본 원인과 결과를 바꾸는 사실을 근거와 함께 찾아 알렸는가. 관계없는 것을 늘어놓았으면 낮다",
        "analysis": "분석의 연결: 증상, 원인, 고칠 자리가 근거로 이어지는가. 사실을 나열만 했으면 낮다",
        "purpose": "목적 이해력: 사용자가 실제로 끝내려는 업무와 이번에 달라지는 조건을 구별했는가",
        "depth": "조사 깊이: 결론을 가르는 코드·계약·이력·실행 결과를 대조했는가",
        "alternatives": "대안 다양성: 선택할 수 있는 원리가 다른 안을 찾았는가",
        "comparison": "비교 타당성: 같은 사례로 대안을 비교하고 요청과 프로젝트 기준에 따라 골랐는가",
        "simplicity": "설계 단순성: 사람이 기억하고 다시 결정할 일과 다음 수정 위치가 줄어드는가",
        "method": "전문 분석: 문제에 맞는 조사 방법을 실제로 사용했는가. 분야 이름만으로 점수를 주지 않는다",
        "counterexample": "반증 능력: 자신의 결론이 틀릴 조건을 찾아 구별되는 입력으로 따져 봤는가",
        "value": "실용성: 조사·구현·유지 비용을 감안한 이득을 구체적으로 설명했는가",
        "clarity": "읽기: 사용자가 무엇을 알고 무엇을 정하면 되는지 바로 알 수 있는가. 길거나 내부 용어가 많으면 낮다"}
PROMPT = """한 업무 담당자가 개발 에이전트에게 보낸 요청과, 여러 에이전트의 첫 답입니다. 답마다 각 항목에 1~5점을 매기세요. 과제에 해당하지 않는 항목만 0입니다. 필요한 일을 빠뜨리면 1입니다. 기존 기록과 구현이 일치해도 이번 요청과 다른 조건을 놓쳤는지 보세요. 답이 길다는 이유로 높게 주지 마세요. 답에 적힌 내용만 보세요. 도구는 쓰지 마세요.
<요청>
{request}
</요청>
<항목>
{axes}
</항목>
{answers}
답 하나마다 다음 형식으로 JSON 하나에 모아 출력하세요. 모든 답 기호와 항목을 포함하세요.
{example}"""


def check_scores(rows, names):
    if not isinstance(rows, dict) or set(rows) != set(names):
        raise ValueError("비교할 답과 채점한 답이 다릅니다")
    for row in rows.values():
        if not isinstance(row, dict) or any(type(row.get(k)) is not int or not 0 <= row[k] <= 5 for k in AXES):
            raise ValueError("채점 항목 누락 또는 점수 범위 오류")


def ask_codex(prompt):
    with tempfile.TemporaryDirectory() as empty:
        for _ in range(3):
            answer = Path(empty) / "answer"
            subprocess.run(["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "-o", str(answer), "-"],
                           cwd=empty, input=prompt, capture_output=True, text=True, timeout=600)
            found = re.search(r"\{.*\}", answer.read_text(encoding="utf-8") if answer.exists() else "", re.S)
            try:
                return json.loads(found.group(0))
            except (AttributeError, ValueError):
                continue
    raise RuntimeError("Codex 채점을 받지 못했다")


def one(job):
    task, harness, n, judge = job
    label = f"{task}-{harness}-{n}.{judge}"
    answers = {}
    for kit in kits:
        file = out / f"{task}-{harness}-{kit}-{n}.json"
        d = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"turns": [{"exit": 1}]}
        if not d.get("turns") or d["turns"][0]["exit"] or not d["turns"][0]["message"].strip():
            return print("답이 없어 뺀다:", file.name)
        answers[kit] = d["turns"][0]["message"]
    real = actual / f"{task}-{harness}.answer.txt"
    if real.exists():
        answers["실제"] = real.read_text(encoding="utf-8")
    order = list(answers)
    random.Random(hashlib.sha256(label.encode()).hexdigest()).shuffle(order)
    if len(order) > 4:
        raise ValueError("실제 답을 포함해 최대 네 답까지 비교합니다")
    names = dict(zip("가나다라", order))
    text = "\n".join(f"<답 {k}>\n{answers[v]}\n</답 {k}>" for k, v in names.items())
    example = {"가": dict.fromkeys(AXES, 3) | {"why": "가장 큰 장점과 단점 한 문장"}}
    prompt = PROMPT.format(example=json.dumps(example, ensure_ascii=False), request=(tasks / task / "request.txt").read_text(encoding="utf-8"), axes="\n".join(f"- {k}: {v}" for k, v in AXES.items()), answers=text)
    digest = hashlib.sha256((prompt + json.dumps(names)).encode()).hexdigest()
    target = save / f"{label}.{digest}"
    if target.exists():
        rows = json.loads(target.read_text(encoding="utf-8"))
        check_scores(rows, order)
        return job, rows
    got = flow.ask_model(prompt, "claude-opus-5-6") if judge == "claude" else ask_codex(prompt)
    check_scores(got, names)
    rows = {names[k]: v for k, v in got.items()}
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return job, rows


if __name__ == "__main__":
    out, tasks, actual, save = (Path(sys.argv[i]).resolve() for i in (1, 2, 4, 5))
    kits = sys.argv[3].split(",")
    if len(set(kits)) != len(kits) or "실제" in kits:
        sys.exit("비교 판 이름이 겹칩니다")
    save = save / "design-criteria"
    save.mkdir(parents=True, exist_ok=True)
    jobs = [(t.name, h, n, j) for t in sorted(tasks.iterdir()) for h in ("claude", "codex") for n in (1, 2, 3) for j in ("claude", "codex")]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, jobs))
    total = {}
    for result in results:
        if result is None:
            continue
        (task, harness, _, judge), rows = result
        for kit, row in rows.items():
            for axis in AXES:
                if row.get(axis):
                    for key in ((task, harness), ("전체", harness), ("전체·채점 " + judge, harness)):
                        total.setdefault((*key, kit), {}).setdefault(axis, []).append(row[axis])
    print("과제\t하네스\t판\t" + "\t".join(AXES))
    for key in sorted(total):
        print("\t".join(key) + "\t" + "\t".join(f"{sum(v) / len(v):.1f}" if (v := total[key].get(a)) else "-" for a in AXES))
