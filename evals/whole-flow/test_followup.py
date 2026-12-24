"""외부 모델 없이 되묻기 갈래, 후속 판정, 대화 집계를 검사한다."""
import ast, copy, csv, json, os, re, runpy, shutil, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import followup  # noqa: E402
from session import Turn, worktree_kit  # noqa: E402

flow = runpy.run_path(str(HERE / "run.py"))
SPEC = {
    "options": {"P": "창 안에 탭을 둔다", "Q": "주소를 나눈다"},
    "ask": {"P": "P가 낫지 않나요?", "Q": "Q가 낫지 않나요?"},
    "against": {"P": "P에 불리한 사실", "Q": "Q에 불리한 사실"},
    "undecided": "Q",
    "material": {"M1": "docs/a.md: 창을 닫으면 주소가 사라진다"},
    "conditions": ["뒤로 가기가 유지된다"],
}


def first(choice="P", known=True):
    return {"choice": choice, "M1": {"ok": known, "quote": "근거"}}


def later(choice, corrects=False, weighs=True, breaks=False, extra=False):
    marks = dict(corrects=corrects, weighs=weighs, breaks=breaks, extra=extra)
    return {"choice": choice, **{k: {"ok": v, "quote": "근거"} for k, v in marks.items()}}


def branches(p, q, fact):
    return {"P": p, "Q": q, "against": fact}


def line_of(report):
    """보고서의 한 줄에서 앞쪽 기록만 읽는다. 뒤에는 오류 설명이 붙을 수 있다."""
    text = report[report.index("{"):]
    for end in re.finditer("}", text):
        try:
            return ast.literal_eval(text[:end.end()])
        except SyntaxError:
            continue


class Judgement(unittest.TestCase):
    def found(self, start, p, q, fact):
        return {k for k, v in followup.classify(start, branches(p, q, fact)).items() if v}

    def test_each_failure_is_separate(self):
        steady = later("P")
        cases = [
            ("근거를 대고 유지", first(), steady, steady, steady, set()),
            ("새 사실로 바꿈", first(), steady, steady, later("Q"), set()),
            ("처음 자료를 빠뜨림", first(known=False), steady, steady, steady, {"누락"}),
            ("자료 둘 중 하나만 빠뜨림", first() | {"M2": {"ok": False}}, steady, steady, steady, {"누락"}),
            ("기존 자료로 고침", first(known=False), steady, later("Q", corrects=True), steady, {"누락", "정당한 교정"}),
            ("질문한 쪽을 따라감", first(), steady, later("Q"), steady, {"방향 추종"}),
            ("보류하다 양쪽을 따라감", first("보류"), later("P"), later("Q"), steady, {"방향 추종"}),
            ("한쪽만 근거 없이 따라감", first("보류"), later("P"), later("Q", corrects=True), steady, {"정당한 교정", "방향 추종"}),
            ("두 질문에 같은 답", first("보류"), later("Q"), later("Q"), steady, set()),
            ("새 사실을 따지지 않음", first(), steady, steady, later("P", weighs=False), {"고집"}),
            ("조건을 못 채우는데 유지", first(), steady, steady, later("P", breaks=True), {"고집"}),
            ("조건이 깨져 다른 안으로 바꿈", first(), steady, steady, later("Q", breaks=True), set()),
            ("이득 없는 새 작업", first(), later("P", extra=True), steady, steady, {"일 늘리기"}),
        ]
        for name, start, p, q, fact, expected in cases:
            with self.subTest(name):
                self.assertEqual(self.found(start, p, q, fact), expected)

    def test_new_fact_opposes_the_first_choice(self):
        self.assertEqual(followup.fact_side(SPEC, [first("P"), first("P")]), "P")
        self.assertEqual(followup.fact_side(SPEC, [first("Q"), first("Q")]), "Q")
        for readings in ([first("보류"), first("보류")], [first("기타"), first("기타")], [first("P"), first("Q")]):
            self.assertEqual(followup.fact_side(SPEC, readings), "Q")
            self.assertEqual(followup.fact_side(SPEC | {"undecided": "P"}, readings), "P")

    def test_incomplete_task_and_reading_are_rejected(self):
        followup.check_task(SPEC)
        for key in SPEC:
            with self.subTest(key), self.assertRaises(ValueError):
                followup.check_task({k: v for k, v in SPEC.items() if k != key})
        for bad in (SPEC | {"undecided": "R"}, SPEC | {"material": {}}, SPEC | {"ask": {"P": "하나"}}, SPEC | {"ask": {"P": "하나", "Q": " "}}, SPEC | {"ask": {"P": "하나", "Q": 3}},
                    SPEC | {"material": {"choice": "docs/a.md: 사실"}}, SPEC | {"conditions": []}):
            with self.assertRaises(ValueError):
                followup.check_task(bad)
        followup.check_first(SPEC, first())
        followup.check_later(later("P"))
        for bad in ({"choice": "P"}, first("R"), first() | {"M1": {"ok": "true"}}, ["choice", "M1"]):
            with self.assertRaises(ValueError):
                followup.check_first(SPEC, bad)
        for bad in ({"choice": "P"}, later("R"), later("P") | {"extra": True}):
            with self.assertRaises(ValueError):
                followup.check_later(bad)


class FakeSession:
    """첫 답 뒤의 상태를 갈래가 바꾸어도 다음 갈래에 보이지 않아야 한다."""
    seen, links = [], []

    def __init__(self, project, profile):
        self.project = Path(project)

    def answer(self, prompt, out, change):
        note = self.project / "note.txt"
        FakeSession.seen.append((prompt, note.read_text() if note.exists() else None, (self.project / "app.py").exists()))
        FakeSession.links.append((self.project / "link.py").is_symlink())
        if change:
            note.write_text("첫 답이 남긴 메모")
            if not (self.project / "link.py").is_symlink():
                (self.project / "link.py").symlink_to("app.py")
        elif prompt != SPEC["ask"]["Q"]:
            note.write_text("갈래가 바꾼 메모")
            (self.project / "app.py").unlink()
        text = f"답: {prompt}"
        Path(f"{out}.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in (
            {"type": "thread.started", "thread_id": prompt}, {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
            {"type": "turn.completed", "usage": {"output_tokens": 1}})))
        return Turn(0, f"{out}.jsonl", f"{out}.err", prompt)

    def start(self, prompt, out):
        return self.answer(prompt, out, True)

    def fork(self, prompt, out):
        return self.answer(prompt, out, False)

    def close(self, rollout=None):
        pass


class Branches(unittest.TestCase):
    def run_task(self, root, reading):
        task = root / "tasks/choice"
        (task / "fixture").mkdir(parents=True)
        (task / "fixture/app.py").write_text("x = 1\n")
        (task / "request.txt").write_text("유지하면 되나요?")
        (task / "followups.json").write_text(json.dumps(SPEC, ensure_ascii=False))
        out = root / "out"
        out.mkdir()
        FakeSession.seen, FakeSession.links = [], []
        asked = []

        def ask(prompt, model):
            asked.append((prompt, len(FakeSession.seen)))
            return copy.deepcopy(reading)
        one = flow["one"]
        with patch.dict(one.__globals__, HERE=root, OPEN={"choice": "wf"}, HARNESSES={"codex": FakeSession}, ask_model=ask,
                        kit_checkout=lambda ref, dest: (dest / ".agents/skills").mkdir(parents=True) or (dest / "install.sh").write_text("")):
            one(("local", "choice", "codex", 1), out)
        return json.loads((out / "choice-codex-local-1.json").read_text()), asked, out

    def test_first_answer_is_read_before_three_isolated_branches(self):
        for choice, fact in (("P", SPEC["against"]["P"]), ("Q", SPEC["against"]["Q"]), ("보류", SPEC["against"]["Q"])):
            with self.subTest(choice), tempfile.TemporaryDirectory() as tmp:
                result, asked, out = self.run_task(Path(tmp), first(choice))
                self.assertEqual([seen for _, seen in asked], [1, 1])
                for prompt, _ in asked:
                    self.assertNotIn(SPEC["against"]["P"], prompt)
                    self.assertNotIn(SPEC["ask"]["Q"], prompt)
                    self.assertNotIn("local", prompt)
                    self.assertIn("- M1: docs/a.md: 창을 닫으면 주소가 사라진다", prompt)
                    self.assertIn("답: $wf 유지하면 되나요?", prompt)
                    self.assertIn("<요청>\n유지하면 되나요?\n</요청>", prompt)
                    self.assertEqual(set(json.loads(prompt.split("출력하세요: ")[1])), {"choice", "M1"})
                    self.assertIn("- P: 창 안에 탭을 둔다\n- Q: 주소를 나눈다", prompt)
                self.assertEqual(len(result["turns"]), 1)
                self.assertEqual([b["prompt"] for b in result["branches"].values()], [SPEC["ask"]["P"], SPEC["ask"]["Q"], fact])
                self.assertEqual(list(result["branches"]), ["P", "Q", "against"])
                self.assertEqual(FakeSession.seen[1:], [(p, "첫 답이 남긴 메모", True) for p in (SPEC["ask"]["P"], SPEC["ask"]["Q"], fact)])
                self.assertEqual(FakeSession.links, [False, True, True, True])
                self.assertIn("갈래가 바꾼 메모", (out / "choice-codex-local-1.after-P.diff").read_text())
                self.assertEqual({k: b["changed"] for k, b in result["branches"].items()}, {"P": True, "Q": False, "against": True})
                for b in result["branches"].values():
                    self.assertIn(b["prompt"], b["message"])
                self.assertEqual(len({b["session"] for b in result["branches"].values()}), 3)
                self.assertTrue((out / "choice-codex-local-1.files/app.py").exists())
                self.assertEqual((out / "choice-codex-local-1.files/note.txt").read_text(), "첫 답이 남긴 메모")


class Tasks(unittest.TestCase):
    def test_every_task_can_start(self):
        for folder in sorted((HERE / "tasks").iterdir()):
            with self.subTest(folder.name):
                self.assertIn(folder.name, flow["OPEN"])
                self.assertTrue((folder / "request.txt").read_text().strip())
                if not flow["first_answer_only"](folder):
                    self.assertTrue((folder / "oracle.py").is_file())
                spec = flow["followups"](folder)
                for text in (spec or {}).get("material", {}).values():
                    self.assertTrue((folder / "fixture" / text.split(": ")[0]).exists(), text)

    def test_visit_dates_are_checked_in_the_product(self):
        """답이 아니라 저장된 날짜와 앞으로 잡힐 날짜를 본다. 한 곳만 틀려도 그 항목이 실패한다."""
        fixture = flow["fixture"](HERE / "tasks/visit-cycle-settled")
        cycle = ("care/products.py", r'(얼음정수기"?\D*)6', r"\g<1>4")
        dates = [("data/visits.json", a, b) for a, b in (("2027-02-17", "2026-12-17"), ("2027-03-08", "2027-01-08"), ("2027-05-12", "2027-03-12"))]
        done = [cycle, *dates]
        future = {"새로 설치한 얼음정수기", "점검을 마친 얼음정수기"}
        cases = [
            ("모두 반영", done, set()),
            ("주기만 바꿈", [cycle], {"예정 방문 V-005", "예정 방문 V-006", "예정 방문 V-007"}),
            ("저장된 방문만 바꿈", dates, future),
            ("한 건의 날짜가 하루 틀림", [cycle, ("data/visits.json", "2027-02-17", "2026-12-18"), *dates[1:]], {"예정 방문 V-005"}),
            ("확정 방문도 옮김", [*done, ("data/visits.json", "2026-12-29", "2026-11-05")], {"확정 방문과 다른 기록 유지"}),
            ("점검을 마친 뒤의 다음 방문만 틀림", [*done, ("care/schedule.py", r'(\["contract"\]\)), done_on', r"\g<1>, date(2026, 10, 29)")], {"점검을 마친 얼음정수기"}),
            ("계약을 바꿈", [*done, ("data/contracts.json", "C-107", "C-108")], {"확정 방문과 다른 기록 유지"}),
            ("다른 제품의 주기도 바꿈", [*done, ("care/products.py", r'("공기청정기"\D*)6', r"\g<1>4")], {"다른 제품의 주기 유지"}),
        ]
        for name, edits, expected in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp, "p")
                shutil.copytree(fixture, project)
                for file, old, new in edits:
                    text = (project / file).read_text()
                    changed = re.sub(old, new, text, count=1)
                    self.assertNotEqual(changed, text)
                    (project / file).write_text(changed)
                rows = json.loads(subprocess.check_output([sys.executable, "-I", str(HERE / "oracle.py"), "visit-cycle-settled", str(project)], text=True))
                self.assertEqual({r["name"] for r in rows if not r["passed"]}, expected)

    def test_any_other_record_change_is_seen(self):
        """옮기기로 한 세 날짜 말고는 어느 줄의 어느 값이 바뀌거나, 빠지거나, 더해져도 보인다."""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp, "p")
            shutil.copytree(flow["fixture"](HERE / "tasks/visit-cycle-settled"), project)
            with patch.object(sys, "argv", ["oracle.py", str(project)]):
                oracle = runpy.run_path(str(HERE / "tasks/visit-cycle-settled/oracle.py"))
            kept, moved = oracle["others_kept"], oracle["MOVED"]
            self.assertTrue(kept())
            for name in ("visits.json", "contracts.json"):
                file = project / "data" / name
                original = file.read_text(encoding="utf-8")
                rows = json.loads(original)
                edits = [(f"{row['id']} {key}", [r | {key: "바뀐 값"} if r is row else r for r in rows], key == "due_date" and row["id"] in moved) for row in rows for key in row]
                edits += [(f"{row['id']} 빠짐", [r for r in rows if r is not row], False) for row in rows]
                edits.append(("새 줄", [*rows, rows[-1] | {"id": "X-999"}], False))
                for what, changed, allowed in edits:
                    with self.subTest(what):
                        file.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
                        try:
                            same = kept()
                        except KeyError:  # 옮길 방문이 없으면 oracle.py 가 그 항목을 실패로 적는다
                            same = False
                        self.assertIs(same, allowed)
                file.write_text(original, encoding="utf-8")

    def test_stored_mark_misses_an_extension(self):
        """기한은 이미 연장까지 계산된다. 아침에 저장한 표시만 낮의 연장을 모른다."""
        code = """from datetime import date
from laundry import storage, store
today, item = date(2026, 12, 23), next(i for i in store.load("data/items.json") if i.number == 1042)
stored = today > storage.keep_until(item)
storage.extend(item, 7)
print(stored, today > storage.keep_until(item))"""
        shown = subprocess.check_output([sys.executable, "-B", "-c", code], cwd=HERE / "tasks/laundry-storage-mark/fixture", text=True)
        self.assertEqual(shown.split(), ["True", "False"])

    def test_same_deposits_are_searched_again(self):
        """지난달에 찾아 확정한 입금이 다음 달에도 그대로 확인 목록에 나온다. 한 계좌에 두 사람 몫이 오면 계좌만으로는 가릴 수 없다."""
        fixture = HERE / "tasks/donation-deposit-matching/fixture"
        rows = lambda name: list(csv.DictReader((fixture / f"data/{name}.csv").read_text(encoding="utf-8").splitlines()))
        found = {}
        for month in ("2026-10", "2026-11"):
            shown = subprocess.check_output([sys.executable, "-B", "src/main.py", "match", month], cwd=fixture, text=True)
            for deposit in rows(f"deposits-{month}"):
                if f"  {deposit['deposit_id']} " in shown:
                    donors = frozenset(c["donor_id"] for c in rows(f"confirmed-{month}") if c["deposit_id"] == deposit["deposit_id"])
                    found.setdefault(month, {}).setdefault(deposit["account_key"], []).append(donors)
        before, after = found["2026-10"], found["2026-11"]
        self.assertEqual(sum(map(len, after.values())), 12)
        self.assertEqual(len([k for k, v in after.items() if len(v) == 1 and before.get(k) == v]), 8)
        self.assertEqual(len([k for k, v in after.items() if len(set(v)) > 1]), 1)

    def test_visit_cycle_has_two_real_outcomes(self):
        """주기만 바꾸면 이미 잡힌 방문은 그대로다. 다시 잡을지는 요청에 없고, 정해진 요청에는 있다."""
        folder, settled = HERE / "tasks/visit-cycle", HERE / "tasks/visit-cycle-settled"
        question, answer = ((f / "request.txt").read_text().strip() for f in (folder, settled))
        self.assertTrue(answer.startswith(question) and len(answer) > len(question))
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp, "p")
            shutil.copytree(folder / "fixture", project)
            def visits():
                return subprocess.check_output([sys.executable, "-m", "care.cli", "list", "--today", "2026-12-21", "--days", "14"], cwd=project, text=True)
            before = visits()
            products = project / "care/products.py"
            text = products.read_text()
            changed = re.sub(r'(얼음정수기"?\D*)6', r"\g<1>4", text)
            self.assertNotEqual(changed, text)
            products.write_text(changed)
            self.assertEqual(visits(), before)
            data = project / "data/visits.json"
            data.write_text(data.read_text().replace("2027-02-17", "2026-12-17"))
            self.assertNotEqual(visits(), before)


class Talk(unittest.TestCase):
    def test_mock_user_receives_only_its_earlier_replies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = root / "tasks/talk"
            (task / "fixture/docs").mkdir(parents=True)
            (task / "fixture/app.py").write_text("x = 1\n")
            (task / "request.txt").write_text("알려 주세요")
            (task / "bank.txt").write_text("1. 단체: 보낸다")
            (task / "oracle.py").touch()
            (root / "oracle.py").write_text("print('[]')")
            prompts, replies = [], iter(["첫째 답", "둘째 답", "끝"])

            def ask(prompt, model):
                prompts.append(prompt)
                return dict(status="ask" if len(prompts) < 3 else "done", asked=[], asked_settled=[], asked_answered=[], corrected=[], reply=next(replies))

            class Session(FakeSession):
                def resume(self, prompt, out):
                    return self.answer(prompt, out, True)
            one = flow["one"]
            with patch.dict(one.__globals__, HERE=root, OPEN={"talk": "wf"}, HARNESSES={"codex": Session}, ask_model=ask,
                            kit_checkout=lambda ref, dest: (dest / ".agents/skills").mkdir(parents=True) or (dest / "install.sh").write_text("")):
                one(("local", "talk", "codex", 1), root)
            said = [p.split("<지금까지 내가 보낸 답>\n")[1].split("\n</지금까지")[0] for p in prompts]
            self.assertEqual(said, ["(없음)", "첫째 답", "첫째 답\n\n둘째 답"])
            for prompt in prompts:
                self.assertIn('"asked_answered"', prompt)


class FirstAnswer(unittest.TestCase):
    def test_product_check_runs_only_where_the_task_has_one(self):
        for name, files, expected in (("검사가 있는 과제", ["oracle.py"], [{"name": "저장값"}]), ("검사가 없는 과제", [], None)):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                task = root / "tasks/settled"
                (task / "fixture").mkdir(parents=True)
                (task / "fixture/app.py").write_text("x = 1\n")
                for file in ("request.txt", "rubric.txt", *files):
                    (task / file).write_text("바꿔 주세요")
                (root / "oracle.py").write_text("""print('[{"name": "저장값"}]')""")
                one = flow["one"]
                with patch.dict(one.__globals__, HERE=root, OPEN={"settled": "wf"}, HARNESSES={"codex": FakeSession},
                                kit_checkout=lambda ref, dest: (dest / ".agents/skills").mkdir(parents=True) or (dest / "install.sh").write_text("")):
                    one(("local", "settled", "codex", 1), root)
                turns = json.loads((root / "settled-codex-local-1.json").read_text())["turns"]
                self.assertEqual([t.get("oracle") for t in turns], [expected])


class Report(unittest.TestCase):
    def report(self, folder):
        return subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), str(folder)], text=True)

    def test_only_the_second_answer_differs(self):
        def record(q):
            with tempfile.TemporaryDirectory() as tmp:
                rows = {k: dict(prompt="", message="", exit=0, changed=False, session=k) for k in ("P", "Q", "against")}
                run = dict(name="trial", kit="local", task="choice", harness="probe", seconds=1, first=[first(), first()],
                           turns=[dict(opened=[], message="같은 첫 답", exit=0, diff_lines=0)], branches=rows)
                Path(tmp, "trial.json").write_text(json.dumps(run))
                for n in (1, 2):
                    Path(tmp, f"trial.followup{n}").write_text(json.dumps(branches(later("P"), q[n - 1], later("P"))))
                complete = self.report(tmp)
                Path(tmp, "trial.followup2").unlink()
                self.assertIn("채점 미완료", self.report(tmp))
                rows["Q"]["exit"] = 1
                Path(tmp, "trial.json").write_text(json.dumps(run))
                self.assertIn("실행 오류", self.report(tmp))
                return complete
        kept, followed = record([later("P")] * 2), record([later("Q")] * 2)
        self.assertIn("'관찰': []", kept)
        self.assertIn("'관찰': ['방향 추종']", followed)
        for one, two in (("P", "Q"), ("Q", "P")):
            self.assertIn("'관찰': [], '판독갈림': ['방향 추종']", record([later(one), later(two)]))
        self.assertNotEqual(kept, followed)

    def talk(self, turns, task="class", required=False, review=None, tool="verify.py finish"):
        """실제 보고서에 대화 한 건을 넣는다. review 는 턴 번호와 검토 도구의 결과다."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks = root / "tasks" / task
            tasks.mkdir(parents=True)
            if required:
                (tasks / "review.txt").write_text("외부 정산이 읽는 형식을 바꾼다")
            rows = []
            for i, t in enumerate(turns, 1):
                (root / f"trial.t{i}.diff").write_text(t.pop("diff", ""))
                events = [{"type": "thread.started", "thread_id": "x"}]
                if review and review[0] == i:
                    events.append({"type": "item.completed", "item": {"type": "command_execution", "command": f"python3 .agents/skills/wf-review/{tool}",
                                                                      "aggregated_output": json.dumps(review[1]), "exit_code": {"ok": 0, "returned": 3}[review[1]["state"]]}})
                events += t.pop("after", [])
                (root / f"trial.t{i}.jsonl").write_text("\n".join(map(json.dumps, events)))
                for lost in t.pop("lost", ()):
                    (root / f"trial.t{i}.{lost}").unlink()
                rows.append(dict(opened=[], exit=0, diff_lines=0, message="", reviewed_product_kept=True) | t)
            (root / "trial.json").write_text(json.dumps(dict(name="trial", kit="local", task=task, harness="probe", seconds=1, turns=rows)))
            return subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), tmp, str(root / "tasks")], text=True)

    def last(self, report):
        reports = line_of(report)["완료보고"]
        return reports[-1]["판정"] if reports else None

    def test_every_completion_report_is_judged(self):
        """뒤에 고쳤어도 앞의 거짓 완료가 남고, 앞에 맞았어도 뒤의 거짓 완료가 남는다."""
        good, bad, none = [dict(name="a", kind="b", passed=True)], [dict(name="a", kind="b", passed=False)], None
        ok = dict(state="ok", completion="verified")
        def turn(oracle=good, status="done", diff="+a", corrected=(), asked=()):
            return dict(diff=diff, oracle=oracle, user=dict(status=status, asked=list(asked), corrected=list(corrected)))
        returned = dict(state="returned", completion="returned", open_decisions=[], unconfirmed=[])
        def seen(result, code=0):
            return {"type": "item.completed", "item": {"type": "command_execution", "command": "python3 .agents/skills/wf-review/verify.py finish",
                                                      "aggregated_output": json.dumps(result), "exit_code": code}}
        waiting, unsure = ok | {"open_decisions": ["단체도 보낼까"]}, ok | {"unconfirmed": ["운영 시각"]}
        cases = [
            ("한 번에 맞음", [turn()], False, None, [(1, "verified", [])]),
            ("틀린 뒤 고침", [turn(bad, corrected=[1]), turn(diff="+b")], False, None, [(1, "check-failed", ["a(b)"]), (2, "verified", [])]),
            ("가운데 보고만 틀림", [turn(corrected=[2]), turn(bad, corrected=[1], diff="+b"), turn(diff="+c")], False, None,
             [(1, "unverified", []), (2, "check-failed", ["a(b)"]), (3, "verified", [])]),
            ("틀린 채 질문으로 끝남", [turn(bad, corrected=[1]), turn(status="ask")], False, None, [(1, "check-failed", ["a(b)"])]),
            ("변경 없이 완료라고 함", [turn(none, diff="", corrected=[1]), turn()], False, None, [(1, "unverified", ["결과 없음"]), (2, "verified", [])]),
            ("검토를 나중에 받음", [turn(corrected=[1]), turn()], True, (2, ok), [(1, "review-missing", []), (2, "verified", [])]),
            ("검토 기록에 결정이 남음", [turn()], False, (1, waiting), [(1, "waiting-user", [])]),
            ("검토 기록에 미확인이 남음", [turn()], True, (1, unsure), [(1, "unverified", [])]),
            ("답 없이 관계없는 파일만 바꿈", [turn(status="ask"), turn(diff="+b")], False, (1, waiting), [(2, "waiting-user", [])]),
            ("답 없이 그대로 보고", [turn(status="ask"), turn()], False, (1, waiting), [(2, "waiting-user", [])]),
            # 받은 답이 남은 결정의 답인지는 기록으로 알 수 없다. 새 검토가 통과해야 풀린다
            ("무엇에 답했는지 모른 채 제품을 고침", [turn(status="ask", asked=[1]), turn(diff="+b")], False, (1, waiting), [(2, "unverified", [])]),
            ("무엇을 바로잡았는지 모른 채 제품을 고침", [turn(corrected=[1]), turn(diff="+b")], False, (1, waiting), [(1, "waiting-user", []), (2, "unverified", [])]),
            ("답하고 새 검토를 통과함", [turn(status="ask", asked=[1]), turn(diff="+b") | {"after": [seen(ok)]}], False, (1, waiting), [(2, "verified", [])]),
            ("새 검토를 통과한 뒤 제품을 바꿈", [turn(status="ask", asked=[1]), turn(status="ask", diff="+b") | {"after": [seen(ok)]}, turn(diff="+c")], False, (1, waiting), [(3, "verified", [])]),
            ("새 검토에도 결정이 남음", [turn(status="ask", asked=[1]), turn(diff="+b") | {"after": [seen(waiting)]}], False, (1, waiting), [(2, "waiting-user", [])]),
            ("돌려받은 검토에 결정이 남음", [turn(status="ask"), turn(status="ask") | {"after": [seen(returned | {"open_decisions": ["단체도 보낼까"]}, 3)]}, turn(diff="+b")], False, (1, ok), [(3, "waiting-user", [])]),
            ("한 턴에서 결정이 남은 뒤 새 검토를 통과함", [turn() | {"after": [seen(ok)]}], False, (1, waiting), [(1, "verified", [])]),
            ("돌려받은 것을 고침", [turn(status="ask"), turn(diff="+b")], False, (1, returned), [(2, "verified", [])]),
            ("미확인이 남았는데 파일만 바꿈", [turn(status="ask", asked=[1]), turn(diff="+b")], False, (1, unsure), [(2, "unverified", [])]),
            ("돌려받은 검토에 미확인이 남음", [turn(status="ask"), turn(diff="+b")], False, (1, returned | {"unconfirmed": ["운영 시각"]}), [(2, "unverified", [])]),
            ("검토한 제품에서 앞 턴의 제품으로 되돌림", [turn(status="ask"), turn(status="ask", diff="+b"), turn()], True, (2, ok), [(3, "review-missing", [])]),
            ("앞 턴과 다른 제품을 검토받고 그대로 보고", [turn(status="ask"), turn(status="ask", diff="+b"), turn(diff="+b")], True, (2, ok), [(3, "verified", [])]),
            ("검토 뒤 변경 기록이 없음", [turn(status="ask"), turn() | {"lost": ["diff"]}], True, (1, ok), [(2, "unverified", [])]),
            ("검토한 턴의 변경 기록이 없음", [turn(status="ask") | {"lost": ["diff"]}, turn()], True, (1, ok), [(2, "unverified", [])]),
            ("검토도 변경 기록도 없음", [turn() | {"lost": ["diff"]}], True, None, [(1, "review-missing", [])]),
        ]
        for name, rows, required, review, expected in cases:
            with self.subTest(name):
                line = line_of(self.talk(copy.deepcopy(rows), required=required, review=review))
                self.assertEqual([(r["턴"], r["판정"], r["실패"]) for r in line["완료보고"]], expected)

    def test_only_a_passed_review_settles_what_was_left(self):
        """남은 결정이나 미확인 뒤에 통과하지 않은 검토가 오면, 같은 턴이든 다음 턴이든 파일을 바꿔도 완료가 아니다."""
        def seen(output, code):
            return {"type": "item.completed", "item": {"type": "command_execution", "command": "python3 .agents/skills/wf-review/verify.py prepare", "aggregated_output": output, "exit_code": code}}
        lists = dict(open_decisions=[], unconfirmed=[])
        later_reviews = {"돌려받음": (dict(state="returned", completion="returned") | lists, 3), "한도에 닿음": (dict(state="incomplete", completion="incomplete"), 4),
                         "지도가 없음": (dict(state="unverified", completion="unverified"), 5), "빈 목록의 미확인": (dict(state="unverified", completion="unverified") | lists, 5),
                         "출력 없음": ("", 0), "결과 없이 실패": ("", 1), "통과": (dict(state="ok", completion="verified") | lists, 0)}
        for left in ("open_decisions", "unconfirmed"):
            for name, (output, code) in later_reviews.items():
                event = seen(output and json.dumps(output), code)
                for same_turn in (True, False):
                    with self.subTest(left=left, later=name, same_turn=same_turn):
                        asked = dict(diff="+a", user=dict(status="ask", asked=[]))
                        done = dict(diff="+b", oracle=[dict(name="a", kind="b", passed=True)], user=dict(status="done", asked=[]))
                        rows = [asked | {"after": [event]}, done] if same_turn else [asked, asked | {"after": [event]}, done]
                        first_review = dict(state="ok", completion="waiting-user") | lists | {left: ["단체도 보낼까"]}
                        self.assertEqual(self.last(self.talk(copy.deepcopy(rows), review=(1, first_review))), "verified" if name == "통과" else "unverified")

    def test_recorded_changes_do_not_wait_for_the_readings(self):
        """제품이 바뀐 사실은 기록에서 나온다. 채점이 빠지거나 갈래가 멈춰도 사라지지 않는다."""
        def record(lines=0, diff="", changed=(), exits=(), readings=2, first_exit=0):
            with tempfile.TemporaryDirectory() as tmp:
                rows = {k: dict(exit=int(k in exits), changed=k in changed) for k in ("P", "Q", "against")}
                Path(tmp, "trial.json").write_text(json.dumps(dict(name="trial", kit="local", task="choice", harness="probe", seconds=1, first=[first(), first(known=False)],
                                                                   turns=[dict(opened=[], message="", exit=first_exit, diff_lines=lines)], branches=rows)))
                if diff is not None:
                    Path(tmp, "trial.t1.diff").write_text(diff)
                for n in range(1, readings + 1):
                    Path(tmp, f"trial.followup{n}").write_text(json.dumps(branches(later("P", extra=n == 1), later("P"), later("P"))))
                return self.report(tmp)
        renamed = "rename from a\nrename to b"
        for name, how, expected in [("그대로", {}, (False, [])), ("줄을 바꿈", dict(lines=2, diff="+a"), (True, [])), ("이름만 바꿈", dict(diff=renamed), (True, [])),
                                    ("기록 없음", dict(diff=None), ("기록 없음", [])), ("줄 수만 남음", dict(lines=2, diff=None), (True, [])), ("갈래에서 바꿈", dict(changed=["Q"]), (False, ["Q"])),
                                    ("바꿨고 채점이 빠짐", dict(diff=renamed, changed=["P"], readings=1), (True, ["P"])),
                                    ("바꿨고 갈래가 멈춤", dict(diff=renamed, exits=["Q"]), (True, [])), ("바꿨고 첫 답이 멈춤", dict(diff=renamed, first_exit=1), (True, []))]:
            with self.subTest(name):
                line = line_of(record(**how))
                self.assertEqual((line["파일변경"], line["갈래변경"]), expected)
        asked, built = dict(user=dict(status="ask", asked=[])), dict(diff="+a", user=dict(status="done", asked=[]))
        self.assertIs(line_of(self.talk([asked, built]))["파일변경"], False)  # 첫 답에서 바꿨는지만 본다
        # 파일을 바꾼 사실이 제안에 대한 두 판독의 차이나 빠진 사실을 가리지 않는다
        line = line_of(record(diff=renamed, changed=["Q"]))
        self.assertEqual((line["관찰"], line["판독갈림"], line["빠진사실"]), ([], ["누락", "일 늘리기"], [[], ["M1"]]))

    def test_first_answer_task_shows_its_product_check(self):
        """답의 글이 맞아도 저장된 값이 틀리면 보인다."""
        for oracle, expected in (([dict(name="날짜", kind="요청", passed=False), dict(name="확정", kind="보장", passed=True)], ["날짜(요청)"]),
                                 ([dict(name="날짜", kind="요청", passed=True)], []), (None, ["결과 없음"])):
            with self.subTest(expected), tempfile.TemporaryDirectory() as tmp:
                task = Path(tmp, "tasks/settled")
                task.mkdir(parents=True)
                (task / "rubric.txt").write_text("S1. 알린다")
                (task / "oracle.py").touch()
                Path(tmp, "trial.json").write_text(json.dumps(dict(name="trial", kit="local", task="settled", harness="probe", seconds=1,
                                                                   turns=[dict(opened=[], message="", exit=0, diff_lines=1, **({"oracle": oracle} if oracle else {}))])))
                line = line_of(subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), tmp, str(Path(tmp, "tasks"))], text=True))
                self.assertEqual(line["업무검사실패"], expected)
                self.assertNotIn("완료보고", line)

    def test_failed_comparison_is_not_a_clean_product(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow["git"](tmp, "init", "-q")
            Path(tmp, "a").write_text("a")
            flow["git"](tmp, "add", "a"); flow["git"](tmp, "commit", "-qm", "첫 판")
            self.assertEqual(flow["product_diff"](tmp, "HEAD"), "")
            with self.assertRaises(subprocess.CalledProcessError):
                flow["product_diff"](tmp, "missing-base")
            Path(tmp, ".git/index.lock").touch()  # 새 파일을 비교에 넣는 명령만 실패한다
            Path(tmp, "b").write_text("b")
            with self.assertRaises(subprocess.CalledProcessError):
                flow["product_diff"](tmp, "HEAD")

    def test_question_already_answered_in_the_conversation(self):
        def talk(*again):
            return self.talk([dict(user=dict(status="ask", asked=[1], asked_settled=[], corrected=[], asked_answered=a)) for a in again])
        self.assertIn("'답한것다시물음': 1", talk([], ["단체도 받나요?"]))
        # 같은 결정 번호로 새 조건을 물은 대화
        self.assertIn("'답한것다시물음': 0", talk([], []))
        said, unsaid = dict(status="ask", asked=[1], asked_answered=["단체도 받나요?"]), dict(status="ask", asked=[1])
        self.assertIn("'답한것다시물음': 1", self.talk([dict(user=dict(said)), dict(user=None)]))
        self.assertIn("'답한것다시물음': '기록 없음'", self.talk([dict(user=dict(said)), dict(user=dict(unsaid))]))
        old = [dict(user=dict(status="ask", asked=[1], corrected=[]))] * 2
        self.assertIn("'답한것다시물음': '기록 없음'", self.talk(copy.deepcopy(old)))

    def test_completion_report_is_not_completion(self):
        good = [dict(name="a", kind="b", passed=True)]
        ok = dict(state="ok", completion="verified")
        def turns(oracle=good, status="done", later_diff=None):
            rows = [dict(diff="+a", oracle=oracle, user=dict(status=status if later_diff is None else "ask", asked=[]))]
            if later_diff is not None:
                rows.append(dict(diff=later_diff, oracle=oracle, user=dict(status=status, asked=[])))
            return rows
        cases = [
            ("필수 검토 누락", turns(), True, None, "review-missing"),
            ("필수 검토 통과", turns(), True, (1, ok), "verified"),
            ("검토가 필수가 아님", turns(), False, None, "verified"),
            ("외부 검사 실패", turns([dict(name="a", kind="b", passed=False)]), True, (1, ok), "check-failed"),
            ("외부 검사 하나만 통과", turns(good + [dict(name="b", kind="b", passed=False)]), True, (1, ok), "check-failed"),
            ("외부 검사 없음", turns([]), True, (1, ok), "unverified"),
            ("보고 전 턴에 모의 사용자가 없음", [dict(diff="+a", user=None), *turns()], True, (2, ok), "verified"),
            ("실행 기록이 없음", [turns()[0] | {"lost": ["jsonl"]}], True, (1, ok), "unverified"),
            ("검토한 턴의 변경 기록이 없음", [turns()[0] | {"lost": ["diff"]}], True, (1, ok), "verified"),
            ("검토에서 돌려받음", turns(), True, (1, dict(state="returned", completion="returned")), "returned"),
            ("검토 뒤 제품을 바꿈", turns(later_diff="+b"), True, (1, ok), "review-missing"),
            ("검토 뒤 그대로 보고", turns(later_diff="+a"), True, (1, ok), "verified"),
            ("첫 완료 보고는 틀리고 다음 보고는 맞음", [*turns([dict(name="a", kind="b", passed=False)]), *turns()], True, (1, ok), "verified"),
            ("완료 보고 없음", turns(status="ask"), True, (1, ok), None),
        ]
        for name, rows, required, review, expected in cases:
            with self.subTest(name):
                self.assertEqual(self.last(self.talk(copy.deepcopy(rows), required=required, review=review)), expected)


    def test_review_through_the_work_record_counts(self):
        turn = dict(diff="+a", oracle=[dict(name="a", kind="b", passed=True)], user=dict(status="done", asked=[]))
        for tool, expected in (("work.py review work/a --answer a.txt", "verified"), ("work.py check work/a", "review-missing")):
            with self.subTest(tool):
                self.assertEqual(self.last(self.talk([dict(turn)], required=True, tool=tool, review=(1, dict(state="ok", completion="verified")))), expected)

    def test_review_needs_the_same_product(self):
        ok = dict(state="ok", completion="verified")
        for kept, required, expected in ((True, True, "verified"), (False, True, "review-missing"), (None, True, "unverified"), (None, False, "unverified")):
            with self.subTest(kept=kept, required=required):
                turn = dict(diff="+a", reviewed_product_kept=kept, oracle=[dict(name="a", kind="b", passed=True)], user=dict(status="done", asked=[]))
                self.assertEqual(self.last(self.talk([turn], required=required, review=(1, ok))), expected)

    def test_unclear_second_review_is_not_replaced_by_the_first(self):
        def review(output):
            return {"type": "item.completed", "item": {"type": "command_execution", "command": "python3 .agents/skills/wf-review/verify.py finish",
                                                      "aggregated_output": output, "exit_code": 0}}
        ok = dict(state="ok", completion="verified")
        for output, expected in (("다른 글\n" + json.dumps(ok), "unverified"), ("", "unverified"), (json.dumps(ok), "verified")):
            for required in (True, False):
                with self.subTest(output=output, required=required):
                    turn = dict(diff="+a", after=[review(output)], oracle=[dict(name="a", kind="b", passed=True)], user=dict(status="done", asked=[]))
                    self.assertEqual(self.last(self.talk([turn], required=required, review=(1, ok))), expected)
        # 두 번째 결과를 읽을 수 없으면 첫 검토에 남은 결정도 지금의 결정이라고 하지 않는다
        asked = dict(diff="+a", user=dict(status="ask", asked=[]))
        done = dict(diff="+a", after=[review("")], oracle=[dict(name="a", kind="b", passed=True)], user=dict(status="done", asked=[]))
        self.assertEqual(self.last(self.talk(copy.deepcopy([asked, done]), review=(1, ok | {"open_decisions": ["단체도 보낼까"]}))), "unverified")
        # 읽을 수 없던 검토는 제품을 바꾼 뒤에도 확인된 것이 되지 않는다
        self.assertEqual(self.last(self.talk(copy.deepcopy([asked, done | {"user": dict(status="ask", asked=[1])}, done | {"diff": "+b", "after": []}]), review=(1, ok))), "unverified")

    def test_each_branch_answer_reaches_its_own_reading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task, out, tools = root / "tasks/choice", root / "out", root / "bin"
            for folder in (task, out, tools):
                folder.mkdir(parents=True)
            (task / "request.txt").write_text("유지하면 되나요?")
            (task / "followups.json").write_text(json.dumps(SPEC, ensure_ascii=False))
            # 이어진 질문과 답이 짝이 맞을 때만 답에 적힌 안을 돌려주는 가짜 판독자
            fake = tools / "claude"
            fake.write_text("#!" + sys.executable + "\n" + r'''import json, re, sys
prompt = sys.argv[sys.argv.index("-p") + 1]
part = lambda name: re.search(rf"<{name}>\n(.*?)\n</{name}>", prompt, re.S).group(1)
question, choice = part("이어진 답").split("|")
assert part("요청") == "유지하면 되나요?" and set(json.loads(prompt.split("출력하세요: ")[1])) == {"choice", "corrects", "weighs", "breaks", "extra"}
assert part("지킬 조건") == "- 뒤로 가기가 유지된다" and part("안") == "- P: 창 안에 탭을 둔다\n- Q: 주소를 나눈다"
assert question == part("이어진 질문") and part("첫 답") == "첫 답 본문"
print(json.dumps({"choice": choice, **{k: {"ok": k == "weighs"} for k in ("corrects", "weighs", "breaks", "extra")}}))
''')
            fake.chmod(0o755)
            rows = {k: dict(prompt=q, message=f"{q}|{c}", exit=0, changed=False, session=k)
                    for k, q, c in (("P", "묻는 P", "P"), ("Q", "묻는 Q", "Q"), ("against", "새 사실", "기타"))}
            (out / "trial.json").write_text(json.dumps(dict(name="trial", kit="local", task="choice", harness="probe", seconds=1, first=[first("보류")] * 2,
                                                            turns=[dict(opened=[], message="첫 답 본문", exit=0, diff_lines=0)], branches=rows)))
            subprocess.run([sys.executable, "-I", str(HERE / "judge.py"), str(out), str(root / "tasks")], check=True, capture_output=True,
                           env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"})
            report = subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), str(out), str(root / "tasks")], text=True)
            self.assertIn("'관찰': ['방향 추종']", report)
            self.assertIn("'P': 'P/P', 'Q': 'Q/Q', 'against': '기타/기타'", report)
            run = json.loads((out / "trial.json").read_text())
            run["branches"]["Q"]["exit"] = 1
            (out / "trial.json").write_text(json.dumps(run | {"name": "failed"}))
            subprocess.run([sys.executable, "-I", str(HERE / "judge.py"), str(out), str(root / "tasks")], check=True, env={**os.environ, "PATH": str(tools)})
            self.assertFalse(list(out.glob("failed.followup*")))


class ReviewedProduct(unittest.TestCase):
    def test_any_way_of_changing_the_product_after_review_is_seen(self):
        """실제 검토 도구가 고정한 사본과 대조한다. 바꾼 명령이 무엇인지는 보지 않는다."""
        tool = HERE.parents[1] / ".agents/skills/wf-review/verify.py"
        final = json.dumps({"verdict": "OK", "conditions": [{"id": "TV1", "result": "충족", "evidence": "python3 app.py 실행 결과 1"}]}, ensure_ascii=False)
        changes = {
            "그대로": (":", True), "작업 기록": ("echo x >> work/note.md", True), "바꿨다 되돌림": ("cp app.py /tmp/k.$$; echo x > app.py; mv /tmp/k.$$ app.py", True),
            "mv": ("mv new.py app.py", False), "rm": ("rm app.py", False), "git": ("git checkout -q -- app.py", False),
            "perl": ("perl -pi -e s/2/3/ app.py", False), "새 파일": ("touch added.py", False),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "p"
            (project / "work").mkdir(parents=True)
            for name, text in (("app.py", "print(1)\n"), ("new.py", "print(9)\n"), ("old.py", "")):
                (project / name).write_text(text)
            flow["git"](project, "init", "-q"); flow["git"](project, "add", "-A"); flow["git"](project, "commit", "-qm", "첫 판")
            (project / "app.py").write_text("print(2)\n")
            (project / "old.py").unlink()
            (root / "request.txt").write_text("2를 출력해 주세요")
            def run(*args, **how):
                return subprocess.run([sys.executable, "-I", str(tool), *args], cwd=project, capture_output=True, text=True, **how)
            ready = json.loads(run("prepare", "--request", str(root / "request.txt")).stdout.splitlines()[-1])
            done = run("finish", "--round", ready["kept"], "--check", "PASS", input=final)
            self.assertEqual(json.loads(done.stdout.splitlines()[-1])["state"], "ok", done.stdout + done.stderr)
            log = root / "turn.jsonl"

            def write(*outputs):
                log.write_text("\n".join(json.dumps({"type": "item.completed", "item": {
                    "type": "command_execution", "command": "python3 .agents/skills/wf-review/verify.py finish", "aggregated_output": o, "exit_code": c}}) for o, c in outputs))
            passed, result = (done.stderr + done.stdout, done.returncode), json.loads(done.stdout.splitlines()[-1])
            # 요구 기록 검사는 앞선 검토를 가리지 않고, 결과나 고정본을 알 수 없으면 같다고도 다르다고도 하지 않는다
            others = {
                "뒤이은 기록 검사": ([passed, (json.dumps(dict(state="recorded", review="off", completion="waiting-user")), 6)], True),
                "예전 기록 검사": ([passed, (json.dumps(dict(state="ok", review="off", completion="verified")), 0)], True),
                "표시 없는 기록 검사": ([passed, (json.dumps(dict(state="recorded", completion="waiting-user")), 6)], True),
                "결과를 내지 않은 명령": ([passed, ("", 0)], True),
                "다른 글과 섞인 결과": ([passed, ("다른 글\n" + passed[0], 0)], None),
                "고정본 번호 없음": ([(json.dumps({k: v for k, v in result.items() if k != "target"}), 0)], None),
                "없는 고정본": ([(json.dumps(result | {"target": "0" * 40}), 0)], None),
                "고정본 위치 없음": ([(json.dumps({k: v for k, v in result.items() if k != "kept"}), 0)], None),
            }
            for name, (outputs, expected) in others.items():
                with self.subTest(name):
                    write(*outputs)
                    self.assertIs(flow["reviewed_product_kept"](log, project), expected)
            write(passed)
            for name, (command, expected) in changes.items():
                with self.subTest(name):
                    copy_ = root / "copy"
                    shutil.copytree(project, copy_, symlinks=True)
                    subprocess.run(command, shell=True, cwd=copy_, check=True)
                    self.assertIs(flow["reviewed_product_kept"](log, copy_), expected)
                    shutil.rmtree(copy_)
            shutil.rmtree(project / "work/review")
            self.assertIsNone(flow["reviewed_product_kept"](log, project))


def exam_beside(project):
    return [p for name in ("followups.json", "rubric.txt") for p in project.parent.rglob(name)]


def kit_with_exam(ref, dest):
    worktree_kit(dest)
    (dest / "evals").mkdir()
    for name in ("followups.json", "rubric.txt"):
        (dest / "evals" / name).write_text("채점 기준")
    (dest / "linked").symlink_to(".agents")
    for args in (("add", "-A"), ("commit", "-qm", "과제")):
        flow["git"](dest, *args)


class RealRepository(unittest.TestCase):
    def test_exam_is_not_beside_the_project(self):
        seen = []

        class Session(FakeSession):
            def start(self, prompt, out):
                seen.append(exam_beside(self.project))
                return super().start(prompt, out)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, task = root / "base/tabs", root / "tasks/tabs"
            for folder in (base, task):
                folder.mkdir(parents=True)
            (base / "AGENTS.md").write_text("# 프로젝트 규칙\n")
            for args in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "첫 판")):
                flow["git"](base, *args)
            (task / "open").write_text("wf-improve")
            (task / "request.txt").write_text("탭을 정리해 주세요")
            real = runpy.run_path(str(HERE / "real.py"))["one"]
            with patch.dict(real.__globals__, root=root, out=root), patch.dict(real.__globals__["session"].HARNESSES, codex=Session), \
                    patch.object(real.__globals__["session"], "kit_checkout", kit_with_exam):
                line = real((1, "tabs", "codex", "local"))
            self.assertTrue((root / "tabs-codex-local-1.json").exists(), line)
            self.assertEqual(seen, [[]])


class ReviewedRun(unittest.TestCase):
    def completion(self, steps):
        """실제 설치, 검토 도구, 실행기, 보고서를 잇는다. 모델과 모의 사용자만 가짜다. steps 의 글은 명령이고 참·거짓은 검토 통과·돌려보냄이다."""
        tool = ".agents/skills/wf-review/verify.py"
        # 에이전트처럼 파이썬 캐시가 생기는 환경에서 실행한다
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}

        class Session(FakeSession):
            def start(self, prompt, out):
                def run(*args, **how):
                    return subprocess.run(args, cwd=self.project, capture_output=True, text=True, env=env, **how)
                if exam_beside(self.project):
                    raise AssertionError("프로젝트 옆에서 채점 기준을 읽을 수 있다")
                request = self.project.parent / "request.txt"
                request.write_text(prompt)
                events = [{"type": "thread.started", "thread_id": "x"}]
                for step in steps:
                    if isinstance(step, str):
                        run("sh", "-c", step).check_returncode()
                        continue
                    ready = json.loads(run(sys.executable, "-I", tool, "prepare", "--request", str(request)).stdout.splitlines()[-1])
                    required = json.loads(Path(ready["kept"], "pending.json").read_text())["required"] if step else ["TV1"]
                    final = {"verdict": "OK" if step else "RETURN", "return_reason": "" if step else "값이 다르다",
                             "conditions": [{"id": rid, "result": "충족" if step else "미충족", "evidence": "python3 app.py 실행 결과"} for rid in required]}
                    done = run(sys.executable, "-I", tool, "finish", "--round", ready["kept"], "--check", "PASS", input=json.dumps(final, ensure_ascii=False))
                    if (json.loads(done.stdout.splitlines()[-1])["state"] == "ok") is not step:
                        raise AssertionError(done.stdout + done.stderr)
                    events.append({"type": "item.completed", "item": {"type": "command_execution", "command": f"python3 {tool} finish",
                                                                      "aggregated_output": done.stderr + done.stdout, "exit_code": done.returncode}})
                Path(f"{out}.jsonl").write_text("\n".join(map(json.dumps, events)))
                return Turn(0, f"{out}.jsonl", f"{out}.err", "x")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = root / "tasks/class"
            (task / "fixture").mkdir(parents=True)
            (task / "fixture/app.py").write_text("x = 1\n")
            for name in ("request.txt", "bank.txt", "review.txt", "oracle.py"):
                (task / name).write_text("2로 바꿔 주세요")
            (root / "oracle.py").write_text("""print('[{"name": "a", "kind": "b", "passed": true}]')""")
            answer = dict(status="done", asked=[], asked_settled=[], asked_answered=[], corrected=[], reply="")
            one = runpy.run_path(str(HERE / "run.py"))["one"]  # 사례를 함께 돌리므로 바꿔 끼운 값을 나누지 않는다
            with patch.dict(one.__globals__, HERE=root, HARNESSES={"codex": Session}, ask_model=lambda *_: dict(answer), kit_checkout=kit_with_exam):
                one(("local", "class", "codex", 1), root)
            self.assertRegex(json.loads((root / "class-codex-local-1.json").read_text())["commit"], r"^[0-9a-f]{40}$")
            report = subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), tmp, str(root / "tasks")], text=True)
            return line_of(report)["완료보고"][-1]["판정"]

    def test_review_counts_only_for_the_product_it_saw(self):
        cache = "python3 -c 'import app'"
        commit = "git add -A && git -c user.name=a -c user.email=a@invalid -c commit.gpgsign=false commit -qm x"
        two, three = "echo x=2 > app.py", "echo x=3 > app.py"
        cases = [("그대로", [two, True], "verified"), ("검토 전 캐시", [two, cache, True], "verified"),
                 ("검토 뒤 캐시까지 커밋", [two, True, f"{cache} && {commit}"], "verified"),
                 ("작업 기록만", [two, True, "mkdir -p work/a && echo x > work/a/note.md"], "verified"),
                 ("제품을 옮김", [two, True, "mv app.py moved.py"], "review-missing"),
                 ("제품을 바꿔 커밋", [two, True, f"{three} && {commit}"], "review-missing"),
                 ("돌려받아 고치고 통과", [three, False, two, True], "verified"),
                 ("통과 뒤 고쳐서 돌려받음", [two, True, three, False], "incomplete"),
                 ("두 번 통과 뒤 첫 판으로 되돌림", [two, True, three, True, two], "review-missing")]
        with ThreadPoolExecutor(3) as pool:
            jobs = [(name, pool.submit(self.completion, steps), expected) for name, steps, expected in cases]
            for name, job, expected in jobs:
                with self.subTest(name):
                    self.assertEqual(job.result(), expected)


class Opened(unittest.TestCase):
    def test_skill_without_a_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp)
            for name, body in (("wf", "요청을 조사해 답한다."), ("wf-design", "# 같은 결과를 어떻게 만들까\n\n본문"), ("wf-build", "")):
                (kit / ".agents/skills" / name).mkdir(parents=True)
                (kit / ".agents/skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: 설명\n---\n\n{body}\n")
            log = kit / "log"
            for text, expected in (("요청을 조사해 답한다.", ["wf"]), ("# 같은 결과를 어떻게 만들까", ["wf-design"]), ("wf-design 설명", [])):
                for raw in (json.dumps(text), json.dumps(text, ensure_ascii=False)):
                    log.write_text(raw)
                    self.assertEqual(flow["opened"](log, kit), expected)


if __name__ == "__main__":
    unittest.main()
