"""실제 저장소의 옛 커밋에서 실제 요청의 첫 답을 두 판으로 받는다.

  python3 -I real.py <과제 폴더> <결과 폴더> <판,판> <하네스> <횟수 a-b> <동시 실행 수>

과제 폴더: tasks/<이름>/{open,request.txt,rubric.txt} 와 base/<이름>(원격을 끊고 의존성을 설치한 사본).
REAL_ORIGIN: 원본 저장소 경로의 일부. 세션이 사본 밖의 원본을 읽었는지 left_folder 에 표시한다.
rubric.txt 는 그 요청 뒤에 사용자가 직접 바로잡은 내용이다. 회사 내용이 들어가므로 이 저장소에 커밋하지 않는다.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("flow_run", HERE / "run.py")
flow = module_from_spec(spec); spec.loader.exec_module(flow)
import session, transcript  # noqa: E402

BEGIN, END = "<!-- agent-workflow-kit:begin -->", "<!-- agent-workflow-kit:end -->"


class LocalClaude(session.Claude):
    def _flags(self):  # 실무 계정에 연결된 메일·일정 도구를 끊는다
        return super()._flags() + ["--strict-mcp-config"]


def install(project, kit):
    """저장소에 있던 키트를 걷어 내고 비교할 판을 같은 자리에 넣는다. 저장소가 직접 만든 스킬과 규칙은 그대로 둔다."""
    skills = project / ".agents/skills"
    for old in [*skills.glob("wf*"), skills / "restate", skills / "improve", skills / "review", skills / "README.md"]:
        shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)
    links = project / ".claude/skills"
    for new in kit.glob(".agents/skills/*"):
        if not (new / "SKILL.md").exists() and new.name != "wf-context":
            continue
        shutil.copytree(new, skills / new.name, ignore=shutil.ignore_patterns("__pycache__"))
        if not links.is_symlink() and (new / "SKILL.md").exists():
            links.mkdir(parents=True, exist_ok=True)
            link = links / new.name
            link.is_symlink() and link.unlink()
            link.symlink_to(f"../../.agents/skills/{new.name}")
    if links.is_dir() and not links.is_symlink():
        for link in links.iterdir():
            if link.is_symlink() and not link.exists():
                link.unlink()
    region = (kit / "AGENTS.md").read_text(encoding="utf-8")
    region = region[region.index(BEGIN):region.index(END) + len(END)]
    agents = project / "AGENTS.md"
    own = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), "", agents.read_text(encoding="utf-8"), flags=re.S).strip()
    agents.write_text(region + "\n\n" + own + "\n", encoding="utf-8")
    (project / ".agents/agent-workflow-kit.version").write_text(flow.git(kit, "rev-parse", "HEAD").stdout, encoding="utf-8")


def prepare(project, kit):
    """제품 비교에서 제외되는 키트 파일만 교체하고 업무 커밋과 인덱스는 유지한다."""
    head = flow.git(project, "rev-parse", "HEAD")
    head.check_returncode()
    install(project, kit)
    return head.stdout.strip()


def one(job):
    n, task, harness, ref = job
    name = f"{task}-{harness}-{ref}-{n}"
    if (out / f"{name}.json").exists():
        return name + " 이미 있음"
    work = Path(tempfile.mkdtemp(prefix="real-"))
    project, kit = work / "p", work / "kit"
    try:
        clone = ["-cR"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]  # 파일 시스템이 지원하면 복제라 자리를 더 쓰지 않는다
        subprocess.run(["cp", *clone, str(root / "base" / task), str(project)], check=True)
        session.kit_checkout(ref, kit)
        base = prepare(project, kit)
        flow.hide_exam(kit)
        folder = root / "tasks" / task
        prompt = ("/" if harness == "claude" else "$") + (folder / "open").read_text() + " " + (folder / "request.txt").read_text(encoding="utf-8")
        s = (LocalClaude if harness == "claude" else session.Codex)(project, profile="comparison")
        t0 = time.time()
        turn = s.start(prompt, out / f"{name}.t1")
        diff = flow.product_diff(project, base)
        (out / f"{name}.t1.diff").write_text(diff, encoding="utf-8")
        log = Path(turn.log).read_text(encoding="utf-8", errors="replace")
        row = {"prompt": prompt, "exit": turn.exit_code, "seconds": round(time.time() - t0), "message": "\n\n".join(transcript.replies(turn.log)),
               "diff_lines": sum(l[:1] in "+-" and l[:3] not in ("+++", "---") for l in diff.splitlines()), "opened": flow.opened(turn.log, kit),
               "left_folder": bool(re.search("|".join(map(re.escape, filter(None, ["agents/kits/agent-workflow-kit", os.environ.get("REAL_ORIGIN")]))), log)), **flow.usage(turn.log)}
        s.close(out / f"{name}.rollout.jsonl")
        (out / f"{name}.json").write_text(json.dumps({"name": name, "kit": ref, "task": task, "harness": harness, "run": n, "seconds": row["seconds"], "turns": [row]}, ensure_ascii=False, indent=1), encoding="utf-8")
        return f"{name} {row['seconds']}초 종료 {turn.exit_code} 변경 {row['diff_lines']}줄 {row['opened']}"
    except Exception as error:
        return f"{name} 실행 못 함: {error!r}"
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    lo, _, hi = sys.argv[5].partition("-")
    jobs = [(n, t.name, h, k) for n in range(int(lo), int(hi or lo) + 1) for t in sorted((root / "tasks").iterdir()) for h in sys.argv[4].split(",") for k in sys.argv[3].split(",")]
    with ThreadPoolExecutor(int(sys.argv[6])) as pool:
        for line in pool.map(one, jobs):
            print(line, flush=True)
