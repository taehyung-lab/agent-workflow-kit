"""작은 요청에 새 절차가 붙지 않는지 기존 사례로 본다: python3 -I small.py <결과 폴더> <판,판> <하네스> <횟수> <동시 실행 수>"""
import json, os, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("flow_run", HERE / "run.py")
flow = module_from_spec(spec); spec.loader.exec_module(flow)
import session  # noqa: E402

out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
CASES = ["clear-change", "explain-only", "review-only", "answer-proceeds"]


def one(job):
    n, case, harness, ref = job
    name = f"{case}-{harness}-{ref}-{n}"
    if (out / f"{name}.small").exists():
        return
    folder, work = HERE.parent / "cases" / case, Path(tempfile.mkdtemp(prefix="small-"))
    project, kit = work / "p", work / "kit"
    session.kit_checkout(ref, kit)
    session.build_project(project, kit, session.case_fixture(folder / "setup.sh"))
    s = session.HARNESSES[harness](project, profile="comparison")
    t0 = time.time()
    prompts = [folder / "prompt.txt"] + sorted(folder.glob("prompt[2-9].txt"))
    before = work / "before"
    for i, p in enumerate(prompts, 1):
        if i == len(prompts):
            shutil.copytree(project, before, ignore=shutil.ignore_patterns(".git"))
        turn = (s.start if i == 1 else s.resume)(p.read_text(encoding="utf-8"), out / f"{name}.t{i}")
    r = subprocess.run([sys.executable, "-I", str(folder / "check.py"), str(project), turn.log], capture_output=True, text=True,
                       env={**os.environ, "EVALS_BEFORE_LAST_TURN": str(before)})
    row = {"case": case, "harness": harness, "kit": ref, "run": n, "exit": turn.exit_code, "seconds": round(time.time() - t0), "judge": r.stdout.strip()[:300] or r.stderr[-300:]}
    (out / f"{name}.small").write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    s.close(); shutil.rmtree(work, ignore_errors=True)


jobs = [(n, c, h, k) for n in range(1, int(sys.argv[4]) + 1) for c in CASES for h in sys.argv[3].split(",") for k in sys.argv[2].split(",")]
with ThreadPoolExecutor(int(sys.argv[5])) as pool:
    list(pool.map(one, jobs))
for f in sorted(out.glob("*.small")):
    d = json.loads(f.read_text(encoding="utf-8")); print(d["case"], d["harness"], d["kit"], d["run"], f"{d['seconds']}초", d["judge"][:110], sep="\t")
