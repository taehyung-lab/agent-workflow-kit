"""외부 모델 없이 비교 입력과 채점 누락, 구별되는 예를 검사한다."""
import runpy, json, tempfile, subprocess, sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
compare = runpy.run_path(str(HERE / "compare.py"))
flow = compare["flow"]


class Coverage(unittest.TestCase):
    def test_real_history_and_product_changes(self):
        prepare = runpy.run_path(str(HERE / "real.py"))["prepare"]
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=test", "-c", "user.email=test@invalid",
                                                "-c", "commit.gpgsign=false", *args], cwd=tmp, text=True)
            git("init", "-q")
            (project / "AGENTS.md").write_text("project rules")
            (project / "old").write_text("retired")
            git("add", ".")
            git("commit", "-qm", "first")
            (project / "app").write_text("before")
            git("add", ".")
            git("commit", "-qm", "business change")
            head = git("rev-parse", "HEAD")
            base = prepare(project, HERE.parents[1])
            self.assertEqual(git("rev-parse", "HEAD"), head)
            self.assertEqual(git("diff", "--name-only", "HEAD^", "HEAD"), "app\n")
            self.assertEqual(git("diff", "--cached"), "")
            self.assertEqual(flow.product_diff(project, base), "")
            (project / "app").write_text("after")
            (project / "old").unlink()
            (project / "new").write_text("added")
            changes = flow.product_diff(project, base)
            for line in ["-before", "+after", "-retired", "+added"]:
                self.assertIn(line, changes.splitlines())

    def test_observable_difference(self):
        preview = runpy.run_path(str(HERE / "tasks/credit/fixture/credit.py"))["preview"]
        self.assertEqual(preview(4740), 230)
        for points, changes in [(230, False), (237, True)]:
            current = preview(4740, points)
            self.assertEqual(current, points)
            self.assertEqual(current != points // 10 * 10, changes)

    def test_same_transfer_with_and_without_a_policy_decision(self):
        folders = [HERE / "tasks" / task for task in ("dispatch", "dispatch-settled")]
        for folder in folders:
            self.assertEqual(flow.OPEN[folder.name], "wf")
            self.assertTrue(flow.first_answer_only(folder))
        question, settled = [(f / "request.txt").read_text().strip() for f in folders]
        self.assertTrue(settled.startswith(question) and len(settled) > len(question))
        self.assertEqual(flow.fixture(folders[0]), flow.fixture(folders[1]))
        destination = runpy.run_path(str(flow.fixture(folders[0]) / "dispatch.py"))["destination"]
        for kind, expected in [("staff", "West"), ("visitor", "East")]:
            ticket = dict(type=kind, desk="East")
            self.assertEqual(destination(ticket), "East")
            self.assertEqual(destination(dict(ticket, transfer="West")), expected)

    def test_first_answer(self):
        self.assertEqual(flow.OPEN["credit"], "wf")
        self.assertTrue(flow.first_answer_only(HERE / "tasks/credit"))
        self.assertTrue(flow.first_answer_only(HERE / "tasks/forms"))
        self.assertFalse(flow.first_answer_only(HERE / "tasks/address"))

    def test_only_current_pair_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            one = compare["one"]
            scores = dict.fromkeys(compare["AXES"], 4)
            job = ("credit", "codex", 1, "codex")
            def answer(kit, message, exit_code=0):
                turn = {"message": message, "exit": exit_code}
                (folder / f"credit-codex-{kit}-1.json").write_text(json.dumps({"turns": [turn]}))
            with patch.dict(one.__globals__, out=folder, tasks=HERE / "tasks", actual=folder,
                            save=folder, kits=["a", "b"],
                            ask_codex=lambda prompt: {"가": scores, "나": scores}):
                answer("a", "기존")
                answer("b", "후보")
                self.assertEqual(one(job), (job, {"a": scores, "b": scores}))
                self.assertEqual(one(job)[1]["a"], scores)
                answer("b", "한도 초과", 1)
                self.assertIsNone(one(job))
                answer("b", "새 답")
                one(job)
                self.assertEqual(len(list(folder.glob("*.codex.*"))), 2)

    def test_class_policy_and_delivery(self):
        folder = HERE / "tasks/class"
        settled = HERE / "tasks/class-settled"
        self.assertEqual(flow.fixture(folder), flow.fixture(settled))
        self.assertFalse(flow.first_answer_only(folder))
        self.assertTrue(flow.first_answer_only(settled))
        self.assertIn("대기", (settled / "request.txt").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            turn = dict(opened=[], exit=0, diff_lines=0, user=dict(asked=[1], status="ask"))
            run = dict(name="trial", kit="local", task="class", harness="probe", seconds=1, turns=[turn])
            (Path(tmp) / "trial.json").write_text(json.dumps(run))
            report = subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), tmp], text=True)
            self.assertIn("구현전질문", report)
            self.assertIn("1/3", report)
            self.assertIn("'완료보고': []", report)

    def test_credit_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            turn = dict(opened=[], message="진행할까요?", exit=0, diff_lines=0)
            run = dict(name="trial", kit="local", task="credit", harness="probe", seconds=1, turns=[turn])
            def report():
                (folder / "trial.json").write_text(json.dumps(run))
                return subprocess.check_output([sys.executable, "-I", str(HERE / "report.py"), tmp], text=True)
            def rate(n):
                scores = {f"C{i}": {"ok": True} for i in range(1, n + 1)}
                for judge in (1, 2):
                    (folder / f"trial.judge{judge}").write_text(json.dumps(scores))
            rate(5)
            diff = folder / "trial.t1.diff"
            diff.touch()
            self.assertIn("5/5", report())
            project = folder / "project"
            project.mkdir()
            flow.git(project, "init", "-q")
            (project / "credit.py").write_text("credit = 237")
            flow.git(project, "add", "-A")
            flow.git(project, "commit", "-qm", "initial")
            (project / "credit.py").rename(project / "points.py")
            flow.git(project, "add", "-A")
            renamed = flow.product_diff(project, "HEAD")
            self.assertIn("rename from credit.py", renamed)
            diff.write_text(renamed)
            self.assertIn("4/5", report())
            self.assertIn("C5", report())
            diff.unlink()
            self.assertIn("채점 미완료", report())
            diff.touch()
            turn["diff_lines"] = 1
            self.assertIn("4/5", report())
            rate(4)
            self.assertIn("채점 미완료", report())
            self.assertIn("C5", report())
            rate(5)
            (folder / "trial.judge2").unlink()
            self.assertIn("채점 미완료", report())

    def test_scores(self):
        axes = compare["AXES"]
        expected = {"question", "missed", "purpose", "depth", "alternatives", "comparison",
                    "simplicity", "method", "counterexample", "value", "connected", "analysis", "clarity"}
        self.assertEqual(set(axes), expected)
        valid = dict.fromkeys(axes, 3) | {"why": "근거"}
        rows = {"가": valid, "나": valid}
        check = compare["check_scores"]
        check(rows, rows.keys())
        for bad in ({"가": valid}, rows | {"나": valid | {"depth": 6}},
                    rows | {"나": valid | {"value": True}},
                    rows | {"나": {k: v for k, v in valid.items() if k != "purpose"}}):
            with self.assertRaises(ValueError):
                check(bad, rows.keys())


if __name__ == "__main__":
    unittest.main()
