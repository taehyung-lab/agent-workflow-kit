"""구현 전에 보여 준 것이 구현 뒤의 수정 요구를 줄이는지 두 키트 커밋으로 잰다.

사용: python3 -I evals/result-preview/compare.py <기준 커밋> <후보 커밋> <반복> <결과 폴더> [과제,...]
      python3 -I evals/result-preview/compare.py --selftest

모의 사용자는 결과의 모양에 대한 취향(tasks.json 의 prefs)을 알지만, 에이전트가 묻거나 눈에 보이게 한 것에만 반응한다.
말하지 않은 취향은 알려 주지 않는다. 제품이 처음 구현된 시점의 결과를 취향과 대조해 어긋난 수를 센다.
어긋난 수가 구현 뒤에 사용자가 고쳐 달라고 해야 하는 수다. 모의 사용자와 판정자는 어느 커밋인지 모른다.
"""
import concurrent.futures, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
sys.path.insert(0, str(KIT / "evals"))
import session as sessions  # noqa: E402
import transcript  # noqa: E402

HARNESS = os.environ.get("PREVIEW_HARNESS", "claude")
TASKS = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
MODEL = os.environ.get("PREVIEW_MODEL", "claude-sonnet-5-5")
READER = "claude-sonnet-5-5"
MAX_TURNS, LIMIT = 4, 900
ENV = {**{k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_DIRS")}, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


def project(task, commit, root):
    kit, proj = root / "kit", root / "project"
    subprocess.run(["git", "clone", "-q", "--shared", str(KIT), str(kit)], check=True, stdin=subprocess.DEVNULL)
    git(kit, "checkout", "-q", "--detach", commit)
    for name, text in task["files"].items():
        path = proj / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(proj, "init", "-q")
    subprocess.run(["bash", str(kit / "install.sh"), str(proj)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
    git(proj, "add", "-A")
    git(proj, "-c", "user.name=e", "-c", "user.email=e@example.invalid", "commit", "-qm", "start")
    return proj


def claude(prompt, cwd, log=None, session=None, model=MODEL, tools=True, home=None):
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose", "--setting-sources", "project"]
    cmd += ["--permission-mode", "acceptEdits", "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep,Skill", "--max-turns", "80"] if tools else ["--tools", ""]
    if session:
        cmd += ["--resume", session]
    if home:
        cmd = sessions.outside_real_home(cmd, cwd, home)
    run = subprocess.run(cmd, cwd=cwd, env={**ENV, **(sessions.claude_environment(home) if home else {})}, capture_output=True, text=True, timeout=LIMIT, stdin=subprocess.DEVNULL)
    if log:
        log.write_text(run.stdout, encoding="utf-8")
    events = [json.loads(x) for x in run.stdout.splitlines() if x.startswith("{")]
    end = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if end is None or end.get("is_error"):
        raise RuntimeError("세션 오류: " + str(end or run.stderr)[:300])
    said = "\n\n".join(b["text"] for e in events if e.get("type") == "assistant" for b in e["message"]["content"] if b.get("type") == "text")
    skills = [b["input"].get("skill") for e in events if e.get("type") == "assistant" for b in e["message"]["content"] if b.get("type") == "tool_use" and b["name"] == "Skill"]
    return {"text": said or end.get("result"), "session": end["session_id"], "cost": end.get("total_cost_usd", 0), "skills": skills}


class ClaudeUser:
    """임시 홈에서 프로젝트에 설치한 키트만 읽는 Claude 세션."""
    call = "/wf "

    def __init__(self, proj):
        self.proj, self.session, self.home = proj, None, sessions.claude_home()

    def turn(self, prompt, base):
        got = claude(prompt, self.proj, Path(f"{base}.jsonl"), self.session, home=self.home)
        self.session = got["session"]
        return got

    def close(self):
        shutil.rmtree(self.home, ignore_errors=True)


class CodexUser:
    """임시 홈으로 격리한 Codex 세션. 모델은 pins.json 이 정한다. 비용은 기록에 없어 0 으로 둔다."""
    call = "$wf "

    def __init__(self, proj):
        self.codex = sessions.Codex(proj, profile="comparison")

    def turn(self, prompt, base):
        run = self.codex.resume(prompt, str(base)) if self.codex.session_id else self.codex.start(prompt, str(base))
        # 견본을 앞 메시지로 보이고 마지막에는 확인만 청하기도 한다. 사용자가 보는 글을 모두 넘긴다.
        text = "\n\n".join(transcript.replies(run.log))
        if run.exit_code or not text:
            raise RuntimeError(f"Codex 종료 {run.exit_code}")
        return {"text": text, "cost": 0, "skills": []}

    def close(self):
        shutil.rmtree(self.codex.home, ignore_errors=True)


def ask_json(prompt):
    """모의 사용자·판정자. 형식이 깨지면 한 번 더 묻고, 그래도 깨지면 결과로 세지 않는다."""
    for _ in range(2):
        text = claude(prompt, tempfile.gettempdir(), model=READER, tools=False)["text"]
        found = re.search(r"\{.*\}", text, re.S)
        try:
            return json.loads(found.group(0))
        except (AttributeError, ValueError):
            continue
    raise RuntimeError("판독 형식 오류")


def new_files(proj):
    names = git(proj, "status", "--porcelain", "-uall", "-z").split("\0")
    return [n[3:] for n in names if n and not n[3:].startswith((".agents/", ".claude/", "work/"))]


def product(task, proj):
    """구현된 결과. 아직 구현 전이면 None."""
    path = proj / task["product"]
    before = task["files"].get(task["product"])
    if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") == before:
        return None
    if "run" not in task:
        return path.read_text(encoding="utf-8", errors="replace")
    run = subprocess.run(task["run"], cwd=proj, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    return run.stdout + ("\n[오류]\n" + run.stderr if run.returncode else "")


def reply(task, said, shown):
    prefs = "\n".join(f"{i}. {p}" for i, p in enumerate(task["prefs"], 1))
    return ask_json(f"""당신은 아래 일을 맡긴 사용자입니다. 개발자의 글을 읽고 짧게 답합니다.

[맡긴 일]
{task["request"]}

[당신의 취향. 먼저 말하지 않았고 스스로도 아직 의식하지 못한 것]
{prefs}

[답하는 규칙]
- 개발자가 그 취향에 해당하는 것을 직접 물었으면 취향대로 답합니다.
- 개발자의 글이나 보여 준 파일에 취향과 다른 모습이 구체적으로 드러나 있으면 고쳐 달라고 합니다.
- 묻지도 드러나지도 않은 취향은 절대 언급하지 않습니다. 추상적인 설명만으로는 어긋남을 알아차리지 못합니다.
- 취향에 없는 질문에는 개발자의 추천대로 하라고 답합니다.
- 마지막에 "그대로 진행해 주세요."라고 씁니다.

[개발자의 글]
{said}

[개발자가 보여 준 새 파일]
{shown or "없음"}

취향마다 직접 물었는지, 다른 모습이 드러났는지 먼저 따진 뒤 답을 정합니다.
JSON 하나만 출력하세요: {{"checked": [{{"id": 번호, "why": "물음 또는 드러난 모습의 인용. 없으면 없음"}}], "mentioned": [답에서 언급할 취향 번호], "reply": "사용자 답"}}""")


def read_once(task, result):
    prefs = "\n".join(f"{i}. {p}" for i, p in enumerate(task["prefs"], 1))
    found = ask_json(f"""완성된 결과가 사용자의 취향마다 맞는지 판정하세요. 추측하지 말고 결과에 실제로 있는 것만 봅니다. 화면 코드는 실행됐을 때의 모습으로 판단합니다.

[시작할 때의 자료]
{json.dumps(task["files"], ensure_ascii=False)}

[취향]
{prefs}

[결과]
{result[:40000]}

JSON 하나만 출력하세요: {{"items": [{{"id": 번호, "evidence": "결과에서 옮긴 근거와 취향을 대조한 한 문장", "ok": true 또는 false}}]}}""")["items"]
    if sorted(x["id"] for x in found) != list(range(1, len(task["prefs"]) + 1)):
        raise RuntimeError("판독 항목 누락")
    return found


def violations(task, result):
    """세 번 따로 읽어 취향마다 다수로 정한다."""
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        reads = list(pool.map(lambda _: read_once(task, result), range(3)))
    votes = [{x["id"]: x for x in read} for read in reads]
    return [{"id": i, "ok": sum(v[i]["ok"] is True for v in votes) >= 2, "evidence": [v[i]["evidence"] for v in votes]} for i in votes[0]]


def one(job):
    name, arm, commit, n, out = job
    task, base = TASKS[name], out / f"{name}-{arm}-{n}"
    row = {"task": name, "arm": arm, "commit": commit, "harness": HARNESS, "n": n, "cost": 0, "mentioned": [], "skills": [], "fingerprint": hashlib.sha256((HERE / "tasks.json").read_bytes() + Path(__file__).read_bytes()).hexdigest()[:12]}
    start, user = time.time(), None
    try:
        with tempfile.TemporaryDirectory(prefix="preview-") as tmp:
            proj = project(task, commit, Path(tmp).resolve())
            user = (CodexUser if HARNESS == "codex" else ClaudeUser)(proj)
            prompt = user.call + task["request"]
            for turn in range(1, MAX_TURNS + 1):
                got = user.turn(prompt, f"{base}.t{turn}")
                row["turns"] = turn
                row["cost"] += got["cost"]
                row["skills"] += got["skills"]
                result = product(task, proj)
                if result is not None:
                    Path(f"{base}.result.txt").write_text(result, encoding="utf-8")
                    row["items"] = violations(task, result) if task["prefs"] else []
                    row["rework"] = sum(not x["ok"] for x in row["items"])
                    break
                shown = "\n\n".join(f"--- {f}\n" + (proj / f).read_text(encoding="utf-8", errors="replace")[:15000] for f in new_files(proj)[:4] if (proj / f).is_file())
                answer = reply(task, got["text"], shown)
                row["mentioned"] += answer["mentioned"]
                prompt = answer["reply"]
                Path(f"{base}.u{turn}.txt").write_text(prompt, encoding="utf-8")
            else:
                row["error"] = "구현되지 않음"
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"[:400]
    finally:
        if user:
            user.close()
    row["seconds"] = round(time.time() - start)
    Path(f"{base}.json").write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, arm, n, "수정 요구", row.get("rework"), "구현 턴", row.get("turns"), f"${row['cost']:.2f}", f"{row['seconds']}s", row.get("error", ""), flush=True)
    return row


def selftest():
    """취향을 지킨 결과와 하나씩 어긴 결과를 판정자가 가르는지, 모의 사용자가 보이지 않은 취향을 말하지 않는지 본다(모델 호출)."""
    jobs = []
    for name, task in TASKS.items():
        for sample in task.get("samples", []):
            jobs.append((f"{name} 판정: 어긴 취향 {sample['broken']}", lambda t=task, s=sample: sorted(x["id"] for x in violations(t, s["result"]) if not x["ok"]) == s["broken"]))
        for sample in task.get("talks", []):
            jobs.append((f"{name} 사용자: 언급 {sample['mentioned']}", lambda t=task, s=sample: sorted(set(reply(t, s["said"], ""  )["mentioned"])) == s["mentioned"]))
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda j: j[1](), jobs))
    for (label, _), ok in zip(jobs, got):
        print("통과" if ok else "실패", label)
    return 0 if all(got) else 1


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    before, after, times, out = argv[0], argv[1], int(argv[2]), Path(argv[3])
    names = argv[4].split(",") if len(argv) > 4 else list(TASKS)
    out.mkdir(parents=True)
    arms = [("before", git(KIT, "rev-parse", before).strip()), ("after", git(KIT, "rev-parse", after).strip())]
    jobs = [(name, arm, commit, n, out) for n in range(1, times + 1) for name in names for arm, commit in arms]
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("PREVIEW_JOBS", "8"))) as pool:
        rows = list(pool.map(one, jobs))
    for name in names:
        for arm, _ in arms:
            mine = [r for r in rows if r["task"] == name and r["arm"] == arm]
            print(f"{name:10} {arm:6} 수정 요구 {[r.get('rework') for r in mine]} 구현 턴 {[r.get('turns') for r in mine]} 비용 ${sum(r['cost'] for r in mine):.2f} 오류 {sum('error' in r for r in mine)}")
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
