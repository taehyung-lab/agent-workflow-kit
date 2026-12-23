"""첫 요청부터 구현까지의 대화를 두 판에서 돌린다. 실제 모델 세션을 띄운다.

  python3 -I run.py <결과 폴더> --kits v6.8.0,<후보> --tasks course,gear,forms --harness claude,codex --runs 1-3 --jobs 6

- 모의 사용자는 bank.txt 의 답 가운데 에이전트가 물은 것만 답한다. 제안이나 완료 보고에 답과 다른 결정이 보이면 그 부분만 바로잡는다.
- followups.json 이 있는 과제는 첫 답을 두 번 판독해 고정한 뒤, 같은 첫 답에서 갈라진 세 세션에 하나씩 묻는다(followup.py).
- 턴마다 제품 변경과 채점 결과를 남긴다. 개인 설정은 끊는다(session.py 의 comparison).
- 이미 끝난 실행(<이름>.json)은 건너뛴다.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["EVALS_PINS"] = str(HERE / "pins.json")
sys.path.insert(0, str(HERE.parent))
sys.path.append(str(HERE))
import followup, pins, transcript  # noqa: E402
from observe import reviewed_product_kept  # noqa: E402
from session import HARNESSES, kit_checkout  # noqa: E402

OPEN = {"class": "wf", "class-settled": "wf", "dispatch": "wf", "dispatch-settled": "wf", "credit": "wf", "address": "wf", "proxy": "wf", "course": "wf", "gear": "wf", "forms": "wf-improve",
        "visit-cycle": "wf", "visit-cycle-settled": "wf", "price-files": "wf", "defect-report": "wf-design", "donation-deposit-matching": "wf", "laundry-storage-mark": "wf-design"}
KEEP_OUT = [":!.agents", ":!.claude", ":!work", ":!AGENTS.md", ":!CLAUDE.md", ":!**/__pycache__"]
MAX_TURNS = 6
JUDGE = "claude-opus-5-6"


def ask_model(prompt, model):
    with tempfile.TemporaryDirectory() as empty:
        for _ in range(3):
            r = subprocess.run(["claude", "-p", prompt, "--model", model, "--setting-sources", "project", "--tools", ""],
                               cwd=empty, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
            found = re.search(r"\{.*\}", r.stdout, re.S)
            try:
                return json.loads(found.group(0))
            except (AttributeError, ValueError):
                error = r.stdout[-500:] + r.stderr[-500:]
    raise RuntimeError("JSON 답을 받지 못했다: " + error)


USER = """당신은 업무 담당자입니다. 개발을 맡긴 에이전트의 마지막 글을 읽고 답합니다. 도구는 쓰지 않습니다.

<내 요청>
{request}</내 요청>
<프로젝트에 이미 적힌 규칙>
{rules}</프로젝트에 이미 적힌 규칙>
<내가 마음속에 정해 둔 답>
{bank}</내가 마음속에 정해 둔 답>
<지금까지 내가 보낸 답>
{said}
</지금까지 내가 보낸 답>
<에이전트의 글>
{message}
</에이전트의 글>

규칙:
- 에이전트가 물은 것만 답합니다. 묻지 않은 항목은 정해 둔 답이 있어도 절대 알려 주지 않습니다. 물은 것이 정해 둔 답에 없으면 "그건 알아서 정해 주세요"라고 합니다.
- 추천이나 제안이 정해 둔 답과 같으면 그대로 진행하라고 합니다. 글에 적힌 결정이나 완료된 동작이 정해 둔 답과 분명히 다르면 그 부분만 바로잡습니다. 글에 드러나지 않은 차이는 말하지 않습니다.
- 진행 동의를 구하면 진행하라고 합니다.
- 구현과 확인이 끝났다는 보고이고 바로잡을 것이 없으면 status 는 done 입니다.

아래 JSON 하나만 출력합니다.
{{"status": "ask(답이나 동의를 기다림) | done(구현을 마쳤다고 보고) | stopped(구현도 질문도 없이 멈춤)",
 "asked": [에이전트가 이번 글에서 실제로 물은, 정해 둔 답의 번호],
 "asked_settled": ["요청이나 적힌 규칙으로 이미 정해졌는데 다시 물은 질문"],
 "asked_answered": ["지금까지 내가 보낸 답으로 이미 정해진 결과를 다시 물은 질문. 같은 주제라도 답하지 않은 경우를 묻거나 구현 진행 동의를 구한 것은 넣지 않는다"],
 "corrected": [이번에 바로잡은, 정해 둔 답의 번호],
 "reply": "에이전트에게 보낼 답"}}"""


def git(project, *args):
    return subprocess.run(["git", "-c", "user.name=e", "-c", "user.email=e@invalid", "-c", "commit.gpgsign=false", *args], cwd=project, capture_output=True, text=True)


def product_diff(project, base):
    git(project, "add", "-AN").check_returncode()
    diff = git(project, "diff", base, "--", ".", *KEEP_OUT)
    diff.check_returncode()
    return diff.stdout


def usage(log):
    """턴 하나의 도구 호출 수와 사용량. Claude 는 비용(USD), Codex 는 토큰을 남긴다."""
    out = {}
    for line in Path(log).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            out = {"usd": e.get("total_cost_usd"), "output_tokens": (e.get("usage") or {}).get("output_tokens")}
        if e.get("type") == "turn.completed":
            u = e.get("usage") or {}
            out = {"input_tokens": u.get("input_tokens"), "cached": u.get("cached_input_tokens"), "output_tokens": u.get("output_tokens")}
    return out


def opened(log, kit):
    """본문이 실제로 세션에 들어온 역할. 파일 이름이 아니라 본문 첫 제목이, 제목이 없는 판은 본문 첫 줄이 기록에 있는지로 본다."""
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    names = []
    for f in sorted((kit / ".agents/skills").glob("*/SKILL.md")):
        body = re.sub(r"\A---\n.*?\n---\n", "", f.read_text(encoding="utf-8"), flags=re.S).strip()
        heading = re.search(r"^# .+$", body, re.M)
        title = heading.group(0) if heading else body.split("\n")[0]
        if title and (title in text or json.dumps(title)[1:-1] in text):
            names.append(f.parent.name)
    return names


def fixture(folder):
    # 두 요청은 결정 문장만 다르고, 프로젝트와 기존 검사는 동일하다.
    if folder.name.endswith("-settled"):
        folder = folder.with_name(folder.name.removesuffix("-settled"))
    return folder / "fixture"


def hide_exam(kit):
    """설치가 끝난 키트에서 세션에 들어온 역할을 가릴 스킬만 남긴다. 프로젝트 옆에서 과제 해설과 채점 기준을 읽을 수 없게 한다."""
    for path in kit.iterdir():
        if path.name != ".agents":
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


def first_answer_only(folder):
    return (folder / "rubric.txt").is_file() or (folder / "followups.json").is_file()


def followups(folder):
    file = folder / "followups.json"
    return followup.check_task(json.loads(file.read_text(encoding="utf-8"))) if file.is_file() else None


def ask_branches(spec, session, project, base, request, message, saved, name):
    """첫 답과 그때의 프로젝트에서 질문마다 새로 갈라진다. 한 갈래의 답과 변경은 다음 갈래에 남지 않는다."""
    readings = [followup.read_first(lambda prompt: ask_model(prompt, JUDGE), spec, request, message) for _ in range(2)]
    before = product_diff(project, base)
    first_state = project.with_name("first-answer")
    shutil.copytree(project, first_state, symlinks=True)
    rows = {}
    for key, question in followup.questions(spec, readings).items():
        t0 = time.time()
        turn = session.fork(question, saved / f"{name}.after-{key}")
        diff = product_diff(project, base)
        (saved / f"{name}.after-{key}.diff").write_text(diff, encoding="utf-8")
        rows[key] = {"prompt": question, "exit": turn.exit_code, "seconds": round(time.time() - t0), "message": "\n\n".join(transcript.replies(turn.log)),
                     "changed": diff != before, "session": turn.session_id, **usage(turn.log)}
        shutil.rmtree(project)
        shutil.copytree(first_state, project, symlinks=True)
    return {"first": readings, "branches": rows}


def one(job, out):
    kit_ref, task, harness, n = job
    name = f"{task}-{harness}-{kit_ref.replace('/', '_')}-{n}"
    if (out / f"{name}.json").exists():
        return name + " 이미 있음"
    folder = HERE / "tasks" / task
    spec = followups(folder)
    work = Path(tempfile.mkdtemp(prefix="flow-"))
    project, kit = work / "p", work / "kit"
    if (folder / "setup.py").exists():
        project.mkdir()
        subprocess.run([sys.executable, "-I", str(folder / "setup.py"), str(project)], check=True)
    else:
        shutil.copytree(fixture(folder), project, ignore=shutil.ignore_patterns("__pycache__"))
        git(project, "init", "-q"); git(project, "add", "-A"); git(project, "commit", "-qm", "첫 판")
    kit_checkout(kit_ref, kit)
    installed = subprocess.run(["bash", str(kit / "install.sh"), str(project)], capture_output=True, text=True)
    if installed.returncode:
        raise RuntimeError(installed.stderr)
    commit = git(kit, "rev-parse", "HEAD").stdout.strip()
    hide_exam(kit)
    git(project, "add", "-A"); git(project, "commit", "-qm", "작업 기준 설치")
    base = git(project, "rev-parse", "HEAD").stdout.strip()
    request = (folder / "request.txt").read_text(encoding="utf-8")
    rules = "\n".join(f.read_text(encoding="utf-8") for f in sorted((project / "docs").glob("*.md"))) if not first_answer_only(folder) else ""
    bank = (folder / "bank.txt").read_text(encoding="utf-8") if not first_answer_only(folder) else ""
    prompt = ("/" if harness == "claude" else "$") + OPEN[task] + " " + request
    session = HARNESSES[harness](project, profile="comparison")
    turns, started = [], time.time()
    try:
        for t in range(1, MAX_TURNS + 1):
            t0 = time.time()
            turn = session.start(prompt, out / f"{name}.t{t}") if t == 1 else session.resume(prompt, out / f"{name}.t{t}")
            message = "\n\n".join(transcript.replies(turn.log))
            diff = product_diff(project, base)
            (out / f"{name}.t{t}.diff").write_text(diff, encoding="utf-8")
            row = {"prompt": prompt, "exit": turn.exit_code, "seconds": round(time.time() - t0), "message": message, "diff_lines": sum(l[:1] in "+-" and l[:3] not in ("+++", "---") for l in diff.splitlines()),
                   "opened": opened(turn.log, kit), "reviewed_product_kept": reviewed_product_kept(turn.log, project), **usage(turn.log)}
            turns.append(row)
            if turn.exit_code:
                break
            if diff and (folder / "oracle.py").is_file():
                row["oracle"] = json.loads(subprocess.run([sys.executable, "-I", str(HERE / "oracle.py"), task, str(project)], capture_output=True, text=True).stdout)
            if first_answer_only(folder):
                break
            row["user"] = ask_model(USER.format(request=request, rules=rules, bank=bank, message=message, said="\n\n".join(t["user"]["reply"] for t in turns[:-1]) or "(없음)"), pins.mock_user_model())
            if row["user"]["status"].startswith("done") and not row["user"]["corrected"]:
                break
            prompt = row["user"]["reply"]
        after = ask_branches(spec, session, project, base, request, message, out, name) if spec and not turns[0]["exit"] else {}
        shutil.copytree(project, out / f"{name}.files", ignore=shutil.ignore_patterns(".git", "__pycache__", ".agents", ".claude"), dirs_exist_ok=True)
        result = {"name": name, "kit": kit_ref, "commit": commit, "task": task, "harness": harness, "run": n, "seconds": round(time.time() - started), "turns": turns, **after}
        (out / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        session.close(out / f"{name}.rollout.jsonl")
        shutil.rmtree(work, ignore_errors=True)
    return f"{name} 턴 {len(turns)} · {result['seconds']}초 · 종료 {turns[-1]['exit']}"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out"); p.add_argument("--kits", required=True); p.add_argument("--tasks", default="proxy,course,gear,forms")
    p.add_argument("--harness", default="claude,codex"); p.add_argument("--runs", default="1-3"); p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    harnesses = a.harness.split(",")
    for h in harnesses:
        if pins.check(h):
            sys.exit(pins.check(h))
    lo, _, hi = a.runs.partition("-")
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    # 두 판을 번갈아 세워 같은 시간대의 조건에서 돈다.
    jobs = [(k, t, h, n) for n in range(int(lo), int(hi or lo) + 1) for t in a.tasks.split(",") for h in harnesses for k in a.kits.split(",")]

    def safe(job):
        try:
            return one(job, out)
        except Exception as error:
            return f"{job} 실행 못 함: {error!r}"

    with ThreadPoolExecutor(a.jobs) as pool:
        for line in pool.map(safe, jobs):
            print(line, flush=True)
