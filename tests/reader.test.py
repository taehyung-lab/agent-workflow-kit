"""요구 독자 훅(wf-ask/reader.py): 독자가 낸 사실·상황 가운데 근거 줄이 실제 파일과 글자로 맞는 것만 주 담당자 입력에 남고,
독자를 돌리지 못해도 세션을 막지 않고 그 사실을 넣는지 본다. 모델은 쓰지 않는다: PATH 앞에 가짜 claude·codex 를 둔다.

임시 프로젝트: 판 v1 에서 save() 가 이름만 저장하고, 지금 작업 트리에서는 이름과 날짜를 저장한다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / ".agents/skills/wf-ask"))
sys.dont_write_bytecode = True
import reader  # noqa: E402

V1 = "def save(item):\n    return {'name': item.name}\n"
NOW = "def save(item):\n    return {'name': item.name, 'date': item.date}\n"
TURN = "저장 동작을 v1 처럼 되돌려 주세요"

FAKE_CLAUDE = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys, time
    task = sys.stdin.read()
    open(os.environ["FAKE_TASK_LOG"], "a").write(task + "\\n=====\\n")
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "slow":
        time.sleep(30)
    if mode == "max-turns":
        print(json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 24}))
        sys.exit(0)
    result = "읽은 내용 정리\\n```json\\n" + open(os.environ["FAKE_TABLE"]).read() + "\\n```"
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 5, "duration_ms": 1200,
                      "result": result, "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 7}}))
""")


FAKE_CODEX = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    task = sys.stdin.read()
    open(os.environ["FAKE_TASK_LOG"], "a").write(" ".join(args) + "\\n" + task + "\\n=====\\n")
    open(args[args.index("-o") + 1], "w").write("표:\\n" + open(os.environ["FAKE_TABLE"]).read())  # 코드 표시 없이 끝에 표만
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 7, "output_tokens": 20}}))
""")


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def table(**changes):
    """판 v1 을 기준으로 한 독자 표 한 벌. 시험마다 필요한 칸만 바꾼다."""
    base = {
        "facts": [{"fact": "v1 의 save 는 이름만 저장한다", "evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}]},
                  {"fact": "지금 save 는 날짜도 저장한다", "evidence": [{"rev": "worktree", "file": "app.py", "line": 2, "text": "'date': item.date"}]}],
        "not_found": [],
        "axes": {"states": [{"name": "날짜가 있는 항목", "where": "app.py"}], "commands": [{"name": "저장", "where": "app.py:1"}]},
        "situations": [{"id": "Q1", "cell": ["날짜가 있는 항목", "저장"], "expect": "날짜가 있는 항목을 저장한다",
                        "results": ["이름만 저장", "이름과 날짜 저장"], "chosen": "이름만 저장", "source": [1], "state": "확정",
                        "decided_by": {"kind": "기준", "quote": "저장 동작을 v1 처럼"}, "observed": {"where": "v1:app.py:2", "value": "이름만 저장"},
                        "evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}]}],
    }
    base.update(changes)
    return base


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / "project"
        self.root.mkdir()
        git(self.root, "init", "-q")
        (self.root / "app.py").write_text(V1)
        git(self.root, "add", "-A")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-qm", "v1")
        git(self.root, "tag", "v1")
        (self.root / "app.py").write_text(NOW)
        shutil.copytree(KIT / ".agents/skills/wf-ask", self.root / ".agents/skills/wf-ask", ignore=shutil.ignore_patterns("__pycache__"))
        (self.tmp / "bin").mkdir()
        for name, body in (("claude", FAKE_CLAUDE), ("codex", FAKE_CODEX)):
            fake = self.tmp / "bin" / name
            fake.write_text(body)
            fake.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.tmp / 'bin'}:{os.environ['PATH']}", "FAKE_TASK_LOG": str(self.tmp / "tasks.txt"),
                    "FAKE_TABLE": str(self.tmp / "table.json")}
        self.env.pop(reader.GUARD, None)

    def hook(self, prompt=TURN, transcript="", host="claude", **env):
        script = self.root / ".agents/skills/wf-ask/reader.py"
        event = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt, "transcript_path": transcript, "model": "m-host"})
        done = subprocess.run([sys.executable, "-I", str(script), "hook", host], input=event, capture_output=True, text=True,
                              env={**self.env, **env}, cwd=self.root, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]

    # 근거 줄 대조
    def problem(self, ev):
        line = reader.evidence_line(ev)
        return "모양이 틀린 근거 줄" if line is None else reader.line_problem(self.root, line)

    def test_line_matches_in_named_revision_and_worktree(self):
        self.assertIsNone(self.problem({"rev": "v1", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}))
        self.assertIsNone(self.problem({"rev": "worktree", "file": "app.py", "line": 2, "text": "'date':item.date"}))

    def test_line_rejects_wrong_text_wrong_line_short_text_and_paths_outside(self):
        cases = [{"rev": "v1", "file": "app.py", "line": 2, "text": "'date': item.date"},  # 지금 판의 글자를 기준 판 근거로 댄 것
                 {"rev": "worktree", "file": "app.py", "line": 1, "text": "'date': item.date"},
                 {"rev": "worktree", "file": "app.py", "line": 2, "text": "name"},
                 {"rev": "worktree", "file": "../outside.py", "line": 1, "text": "def save(item):"},
                 {"rev": "v9", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}]
        (self.tmp / "outside.py").write_text("def save(item):\n")
        for ev in cases:
            self.assertIsNotNone(self.problem(ev), ev)

    def test_table_found_without_code_fence_even_when_it_ends_with_small_objects(self):
        text = "정리\n" + json.dumps(table(), ensure_ascii=False)
        self.assertEqual(reader.last_json(text)["situations"][0]["id"], "Q1")
        with self.assertRaises(reader.ReaderFailed):
            reader.last_json('근거 {"rev": "v1", "file": "app.py"}')

    # 표 대조
    def test_forged_fact_is_dropped_and_true_fact_kept(self):
        forged = {"fact": "v1 도 날짜를 저장한다", "evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "'date': item.date"}]}
        kept, result, dropped = reader.checked(table(facts=table()["facts"] + [forged]), self.root, [TURN], None)
        self.assertEqual([f["fact"] for f in kept["facts"]], ["v1 의 save 는 이름만 저장한다", "지금 save 는 날짜도 저장한다"])
        self.assertTrue(any("v1 도 날짜를 저장한다" in d for d in dropped))
        self.assertEqual([i["id"] for i in result["settled"]], ["Q1"])

    def test_reference_decision_without_matching_line_becomes_open(self):
        bad = table()["situations"][0] | {"evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "'date': item.date"}],
                                          "default": "이름만 저장", "default_by": "추천: 기준 판", "ask": "날짜가 있는 항목을 저장하면 날짜도 남길까요?"}
        kept, result, dropped = reader.checked(table(situations=[bad]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q1"])
        self.assertEqual(kept["situations"][0]["state"], "미정")
        self.assertTrue(any("미정으로 내렸다" in d for d in dropped))

    def test_quote_not_said_by_user_becomes_open(self):
        bad = table()["situations"][0] | {"decided_by": {"kind": "기준", "quote": "사용자가 하지 않은 말입니다"}}
        _, result, _ = reader.checked(table(situations=[bad]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q1"])

    def test_situation_outside_the_axes_is_dropped_without_losing_the_rest(self):
        stray = table()["situations"][0] | {"id": "Q2", "cell": ["없는 상태", "저장"]}
        kept, result, dropped = reader.checked(table(situations=table()["situations"] + [stray]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in kept["situations"]], ["Q1"])
        self.assertEqual(len(kept["facts"]), 2)
        self.assertTrue(any("Q2: 표에 없는 칸" in d for d in dropped))

    def test_next_table_may_not_drop_rows_of_the_previous_one(self):
        with self.assertRaises(reader.ReaderFailed):
            reader.checked(table(situations=[]), self.root, [TURN, "진행"], table())

    # 훅 전체
    def test_hook_injects_only_checked_facts_and_saves_the_table(self):
        forged = {"fact": "v1 도 날짜를 저장한다", "evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "'date': item.date"}]}
        (self.tmp / "table.json").write_text(json.dumps(table(facts=table()["facts"] + [forged]), ensure_ascii=False))
        text = self.hook()
        facts = text.split("정해진 상황")[0]
        self.assertIn("v1 의 save 는 이름만 저장한다 (v1:app.py:2)", facts)
        self.assertNotIn("v1 도 날짜를 저장한다", facts)
        self.assertIn("대조를 통과하지 못해 뺀 주장", text)
        self.assertIn("날짜가 있는 항목을 저장한다 → 이름만 저장", text)
        saved = json.loads((self.root / "work/ask/reader.json").read_text())
        self.assertEqual(saved["turns"], [TURN])
        runs = list((self.root / "work/ask/reader-runs").glob("*.json"))
        run = json.loads(runs[0].read_text())["run"]
        self.assertEqual({k: run[k] for k in ("tokens", "cached")}, {"tokens": 127, "cached": 7})  # Codex 와 같은 칸: 전체(캐시 포함)와 캐시 몫
        task = (self.tmp / "tasks.txt").read_text()
        self.assertIn("v1", task.split("## 판 목록")[1])  # 독자가 가리킨 판을 실제 이름으로 옮길 수 있게 태그를 넘긴다
        self.assertIn("## 이전 표\n없음", task)
        self.assertEqual(list((self.root / ".agents").rglob("__pycache__")), [])  # 키트 폴더에 바이트코드를 남기지 않는다

    def test_hook_passes_previous_table_on_the_next_turn(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        self.hook()
        transcript = self.tmp / "t.jsonl"
        transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in [
            {"type": "user", "message": {"role": "user", "content": TURN}},
            {"type": "api-request-blob", "message": {"role": "user", "content": [{"type": "text", "text": TURN}]}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "x"}]}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "확인했습니다."}]}}]) + "\n")
        self.hook(prompt="진행", transcript=str(transcript))
        second = (self.tmp / "tasks.txt").read_text().split("=====")[1]
        self.assertIn('"id": "Q1"', second.split("## 이전 표")[1].split("## 대화")[0])
        self.assertIn("### 사용자 말 2\n진행", second)
        self.assertIn("### 보낸 글(말 1 뒤, 출처 아님)\n확인했습니다.", second)

    def test_codex_hook_reads_codex_transcript_and_runs_codex_reader_read_only(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        transcript = self.tmp / "rollout.jsonl"
        item = lambda role, kind, text: {"type": "response_item", "payload": {"type": "message", "role": role, "content": [{"type": kind, "text": text}]}}
        said = {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": [{"type": "text", "text": TURN}]}}}
        transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in [  # 실제 Codex 기록의 순서
            item("user", "input_text", "# AGENTS.md instructions for /x\n\n<INSTRUCTIONS>\n작업 기준\n</INSTRUCTIONS>"),
            item("user", "input_text", "<environment_context>\n  <cwd>/x</cwd>\n</environment_context>"),
            item("user", "input_text", TURN), said,
            item("developer", "input_text", "[요구 조사 결과] 훅이 넣은 글"),
            item("assistant", "output_text", "확인했습니다.")]) + "\n")
        text = self.hook(prompt="진행", transcript=str(transcript), host="codex")
        self.assertIn("v1 의 save 는 이름만 저장한다 (v1:app.py:2)", text)
        call = (self.tmp / "tasks.txt").read_text()
        args = call.splitlines()[0].split()
        self.assertEqual(args[:2], ["exec", "--ephemeral"])
        self.assertEqual(args[args.index("-s") + 1], "read-only")
        self.assertEqual(args[args.index("-m") + 1], "m-host")  # 말을 받은 Codex 와 같은 모델
        self.assertIn("### 사용자 말 1\n" + TURN + "\n\n### 보낸 글(말 1 뒤, 출처 아님)\n확인했습니다.\n\n### 사용자 말 2\n진행", call)
        self.assertNotIn("훅이 넣은 글", call)
        self.assertNotIn("environment_context", call)
        self.assertNotIn("AGENTS.md instructions", call)
        runs = list((self.root / "work/ask/reader-runs").glob("*.json"))
        self.assertEqual({k: json.loads(runs[0].read_text())["run"][k] for k in ("tokens", "cached")}, {"tokens": 120, "cached": 7})

    def test_run_record_has_the_same_fields_for_both_tools(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        shapes = []
        for host in ("claude", "codex"):
            shutil.rmtree(self.root / "work", ignore_errors=True)
            self.hook(host=host)
            shapes.append(sorted(json.loads(next((self.root / "work/ask/reader-runs").glob("*.json")).read_text())["run"]))
        self.assertEqual(shapes[0], shapes[1])

    def test_malformed_table_parts(self):
        broken = table()["facts"][0] | {"fact": "근거가 글자", "evidence": ["app.py:2"]}
        kept, _, dropped = reader.checked(table(facts=table()["facts"] + [broken]), self.root, [TURN], None)
        self.assertEqual(len(kept["facts"]), 2)  # 모양이 틀린 근거의 주장만 빠지고 나머지는 남는다
        self.assertTrue(any("근거가 글자" in d for d in dropped))
        with self.assertRaises(reader.ReaderFailed):
            reader.checked(table(situations="Q1"), self.root, [TURN], None)

    def test_unreadable_transcript_is_reported_not_treated_as_a_new_conversation(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        text = self.hook(prompt="진행", transcript=str(self.tmp))  # 폴더라 읽을 수 없다
        self.assertIn("대화 기록을 읽지 못했다", text)
        self.assertFalse((self.tmp / "tasks.txt").exists())  # 앞선 말 없이 독자를 돌리지 않는다

    def test_missing_transcript_file_is_the_first_turn(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        text = self.hook(transcript=str(self.tmp / "not-yet.jsonl"))  # 첫 말에는 기록 파일이 아직 없을 수 있다
        self.assertIn("v1 의 save 는 이름만 저장한다", text)

    def test_revision_that_looks_like_an_option_is_not_passed_to_git(self):
        planted = self.tmp / "planted"
        problem = self.problem({"rev": f"--output={planted}", "file": "app.py", "line": 2, "text": "return {'name': item.name}"})
        self.assertIsNotNone(problem)
        self.assertEqual(list(self.tmp.glob("planted*")), [])  # 읽기 전용 훅이 파일을 만들지 않는다

    def test_hook_reports_failure_without_blocking(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        self.assertIn("독자가 끝내지 못했다(error_max_turns", self.hook(FAKE_MODE="max-turns"))
        (self.tmp / "table.json").write_text("표 없음")
        self.assertIn("표 JSON 이 없다", self.hook())

    def test_reader_time_limit(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(self.env | {"FAKE_MODE": "slow"})
        with self.assertRaises(reader.ReaderFailed) as caught:
            reader.run_reader("과제", self.root, timeout=1)
        self.assertIn("1초 안에 끝나지 않아", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
