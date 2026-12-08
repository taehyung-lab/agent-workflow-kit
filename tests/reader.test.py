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
    denials = [{"tool_name": "Bash", "tool_input": {"command": "git -C /x show v1:app.py"}}] if mode == "denied" else []
    if mode == "max-turns":
        print(json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 24}))
        sys.exit(0)
    result = "읽은 내용 정리\\n```json\\n" + open(os.environ["FAKE_TABLE"]).read() + "\\n```"
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 5, "duration_ms": 1200,
                      "result": result, "permission_denials": denials, "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 7}}))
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
        "changes": [{"id": "C1", "what": "save 가 저장하는 칸", "evidence": [{"rev": "worktree", "file": "app.py", "line": 2, "text": "'date': item.date"}]}],
        "situations": [{"id": "Q1", "change": "C1", "scope": "요청", "expect": "날짜가 있는 항목을 저장한다",
                        "results": ["이름만 저장", "이름과 날짜 저장"], "chosen": "이름만 저장", "source": [1], "state": "확정",
                        "decided_by": {"kind": "기준", "quote": "저장 동작을 v1 처럼"}, "observed": {"where": "v1:app.py:2", "value": "이름만 저장"},
                        "evidence": [{"rev": "v1", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}]}],
    }
    base.update(changes)
    return base


def open_row(**changes):
    """사용자만 정할 줄 한 벌(미정)."""
    row = {"id": "Q2", "change": "C1", "scope": "요청", "expect": "날짜가 있는 항목을 저장한다", "results": ["날짜도 남김", "날짜를 뺌"],
           "source": [1], "state": "미정", "evidence": [], "ask": "날짜가 있는 항목을 저장할 때 날짜도 남길까요?",
           "default": "날짜도 남김", "default_by": "추천: 지금 동작"}
    row.update(changes)
    return row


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

    def hook(self, prompt=TURN, transcript="", host="claude", session="s1", **env):
        script = self.root / ".agents/skills/wf-ask/reader.py"
        event = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt, "transcript_path": transcript, "model": "m-host",
                            "session_id": session})
        done = subprocess.run([sys.executable, "-I", str(script), "hook", host], input=event, capture_output=True, text=True,
                              env={**self.env, **env}, cwd=self.root, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout.strip() else None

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

    def test_rows_outside_what_the_user_named_close_only_by_answer_or_agreement(self):
        # 같은 모양·사라지는 것·기준에 없음: 사용자가 말하지 않은 범위라 요청 인용·기준 관찰로는 정하지 못한다
        for scope in ("같은 모양", "사라지는 것", "기준에 없음"):
            row = table()["situations"][0] | {"scope": scope}
            _, result, dropped = reader.checked(table(situations=[row]), self.root, [TURN], None)
            self.assertEqual([i["id"] for i in result["open"]], ["Q1"], scope)
            self.assertTrue(any(scope in d for d in dropped), scope)
        _, result, _ = reader.checked(table(), self.root, [TURN], None)  # 요청 갈래는 기준으로 정해진다
        self.assertEqual([i["id"] for i in result["settled"]], ["Q1"])

    def test_row_without_a_known_scope_is_not_settled(self):
        row = {k: v for k, v in table()["situations"][0].items() if k != "scope"}
        _, result, _ = reader.checked(table(situations=[row]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q1"])
        # 실측: 갈래 칸과 결정 출처 칸이 둘 다 kind 였을 때 독자가 갈래에 '답'을 적었다. 갈래 값이 아니면 정하지 않는다
        _, result, _ = reader.checked(table(situations=[row | {"scope": "답"}]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q1"])

    def test_general_approval_settles_only_a_question_the_user_was_shown(self):
        previous = table(situations=[open_row()])
        approved = open_row(state="확정", chosen="날짜도 남김", decided_by={"kind": "답", "quote": "진행해주세요"}, source=[2])
        turns = [TURN, "진행해주세요"]
        _, result, dropped = reader.checked(table(situations=[approved]), self.root, turns, previous, ["바로 고쳤습니다.", ""])
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])  # 질문을 보이지 않았다: 진행은 그 줄을 정하지 않는다
        _, result, _ = reader.checked(table(situations=[approved]), self.root, turns, previous, [f"정해 주세요: {open_row()['ask']}", ""])
        self.assertEqual([i["id"] for i in result["settled"]], ["Q2"])

    def test_answer_counts_only_after_the_user_received_the_question(self):
        # 이름만 '답'인 요청 인용: 질문을 보내기 전 첫 말로 요청 밖 결정을 닫지 못한다
        named = open_row(scope="같은 모양", state="확정", chosen="날짜를 뺌", decided_by={"kind": "답", "quote": TURN})
        _, result, dropped = reader.checked(table(situations=[named]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])
        self.assertTrue(any("Q2" in d and "같은 모양" in d for d in dropped))
        # 같은 줄이 요청 갈래면 그 요청 인용으로 정해진다(실측: Codex 독자가 첫 말의 요청 인용을 '답'이라 적었다)
        _, result, _ = reader.checked(table(situations=[named | {"scope": "요청"}]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["settled"]], ["Q2"])
        self.assertEqual(result["settled"][0]["decided_by"]["kind"], "요청")
        # 앞 말이 미정으로 남긴 줄에 이번 말이 결과를 직접 말했다: 보낸 글이 질문을 다른 말로 옮겼어도 답이다
        answer = "날짜는 빼 주세요"
        said = open_row(scope="같은 모양", state="확정", chosen="날짜를 뺌", decided_by={"kind": "답", "quote": answer}, source=[2])
        _, result, _ = reader.checked(table(situations=[said]), self.root, [TURN, answer],
                                      table(situations=[open_row(scope="같은 모양")]), ["날짜를 함께 저장할지 정해 주세요.", ""])
        self.assertEqual([i["id"] for i in result["settled"]], ["Q2"])
        # 출처에 이번 말을 끼워 넣어도 인용이 앞 말(요청)이면 답이 아니다
        mixed = said | {"source": [1, 2], "decided_by": {"kind": "답", "quote": TURN}}
        _, result, _ = reader.checked(table(situations=[mixed]), self.root, [TURN, "음 글쎄"],
                                      table(situations=[open_row(scope="같은 모양")]), ["날짜를 함께 저장할지 정해 주세요.", ""])
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])

    def test_general_approval_chooses_only_the_default_it_was_shown(self):
        previous = table(situations=[open_row()])
        other = open_row(state="확정", chosen="날짜를 뺌", decided_by={"kind": "답", "quote": "진행해주세요"}, source=[2])
        _, result, _ = reader.checked(table(situations=[other]), self.root, [TURN, "진행해주세요"], previous, [open_row()["ask"], ""])
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])  # 기본값은 '날짜도 남김'이었다

    def test_default_outside_results_drops_only_the_default(self):
        bad = open_row(default="날짜를 지운다")
        kept, result, dropped = reader.checked(table(situations=[bad]), self.root, [TURN], None)
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])
        self.assertNotIn("default", kept["situations"][0])
        self.assertTrue(any("Q2" in d and "기본값" in d for d in dropped))
        self.assertIn(bad["ask"], "\n".join(reader.situations.compose(result, kept)))

    def test_previous_rows_the_next_table_dropped_are_carried_by_code(self):
        # 실측: 둘째 말의 독자가 이전 상태 이름을 다르게 쓰거나 줄을 빼면 표 전체가 버려져 새 결정이 전달되지 않았다
        previous = table(situations=table()["situations"] + [open_row()])
        renamed = table(changes=[], situations=[open_row(id="Q3", ask="저장 실패를 알릴까요?")])
        kept, result, dropped = reader.checked(renamed, self.root, [TURN, "그리고 실패도요"], previous)
        self.assertEqual([i["id"] for i in kept["situations"]], ["Q1", "Q2", "Q3"])
        self.assertEqual(kept["situations"][0]["state"], "확정")
        self.assertEqual([c["id"] for c in kept["changes"]], ["C1"])
        self.assertEqual(len(kept["facts"]), 2)

    def test_previous_open_row_is_not_closed_without_a_user_answer(self):
        previous = table(situations=[open_row()])
        closed = open_row(state="확정", chosen="날짜도 남김", decided_by={"kind": "기준", "quote": "저장 동작을 v1 처럼"},
                          observed={"where": "v1:app.py:2", "value": "날짜도 남김"},
                          evidence=[{"rev": "v1", "file": "app.py", "line": 2, "text": "return {'name': item.name}"}])
        kept, result, dropped = reader.checked(table(situations=[closed]), self.root, [TURN, "진행"], previous)
        self.assertEqual([i["id"] for i in result["open"]], ["Q2"])
        self.assertTrue(any("Q2" in d and "이전 표" in d for d in dropped))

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

    def test_refused_reader_commands_are_recorded(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        self.hook(FAKE_MODE="denied")
        run = json.loads(next((self.root / "work/ask/reader-runs").glob("*.json")).read_text())["run"]
        self.assertEqual(run["denied"], ["Bash: git -C /x show v1:app.py"])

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

    def test_previous_decided_row_reopens_only_with_a_quote_the_user_said(self):
        reopened = open_row(id="Q1")
        kept, result, dropped = reader.checked(table(situations=[reopened]), self.root, [TURN, "진행"], table())
        self.assertEqual([i["id"] for i in result["settled"]], ["Q1"])  # 근거 없이 다시 묻지 않는다
        with_reason = open_row(id="Q1", reopened_by={"kind": "답", "quote": "날짜도 같이 남겨야 하나 고민돼요"}, source=[2])
        _, result, _ = reader.checked(table(situations=[with_reason]), self.root, [TURN, "날짜도 같이 남겨야 하나 고민돼요"], table())
        self.assertEqual([i["id"] for i in result["open"]], ["Q1"])

    # 쓰기 막기: 이번 말에 처음 생긴 "사용자만 정할 것"이 있으면 사용자에게 보이기 전에는 제품 파일을 쓰지 못한다
    def gate(self, path, tool="Write", session="s1", transcript="", **env):
        script = self.root / ".agents/skills/wf-ask/reader.py"
        tool_input = {"command": path} if tool == "Bash" else {"file_path": path if path.startswith("/") else str(self.root / path)}
        event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(self.root),
                            "session_id": session, "transcript_path": transcript})
        done = subprocess.run([sys.executable, "-I", str(script), "gate"], input=event, capture_output=True, text=True,
                              env={**self.env, **env}, cwd=self.root, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout.strip() else None

    def test_new_user_decision_blocks_product_writes_until_the_user_has_seen_it(self):
        (self.tmp / "table.json").write_text(json.dumps(table(situations=table()["situations"] + [open_row()]), ensure_ascii=False))
        self.hook()
        denied = self.gate("app.py")
        self.assertEqual(denied["permissionDecision"], "deny")
        self.assertIn(open_row()["ask"], denied["permissionDecisionReason"])
        self.assertIsNone(self.gate("work/ask/notes.md"))  # 키트 기록은 제품 파일이 아니다
        # 셸 명령은 쓰는지 글자로 가를 수 없다(실측: sed -i·cat >·python 으로 고쳤다): 그 말 안에서는 셸을 막고 Read·Grep 으로 읽는다
        self.assertEqual(self.gate("sed -i '' s/a/b/ app.py", tool="Bash")["permissionDecision"], "deny")
        transcript = self.tmp / "t.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": TURN}}) + "\n")
        self.hook(prompt="진행", transcript=str(transcript))  # 답을 받은 다음 말: 같은 질문이 남아도 이미 보였다
        self.assertIsNone(self.gate("app.py"))

    def test_no_new_decision_or_failed_reader_does_not_block(self):
        (self.tmp / "table.json").write_text(json.dumps(table(), ensure_ascii=False))
        self.hook()
        self.assertIsNone(self.gate("app.py"))
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row()]), ensure_ascii=False))
        self.hook()
        self.assertEqual(self.gate("app.py", tool="Edit")["permissionDecision"], "deny")
        self.hook(FAKE_MODE="max-turns")  # 조사가 실패한 말은 막을 근거가 없다: 앞 말의 질문으로 막지 않는다
        self.assertIsNone(self.gate("app.py"))

    def test_question_already_in_a_sent_reply_does_not_block_again(self):
        # 앞선 표와 연결이 끊겨도(슬래시 명령·대화 압축) 보낸 글에 질문이 그대로 있으면 사용자는 이미 받았다
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row()]), ensure_ascii=False))
        transcript = self.tmp / "t.jsonl"
        transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in (
            {"type": "user", "message": {"role": "user", "content": TURN}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "정해 주세요: " + open_row()["ask"]}]}})) + "\n")
        (self.root / "work/ask/reader.json").unlink(missing_ok=True)
        self.hook(prompt="날짜도 남겨 주세요", transcript=str(transcript))
        self.assertIsNone(self.gate("app.py"))

    # 질문 창(Claude AskUserQuestion): 질문은 도구 호출(assistant tool_use), 답은 도구 결과(user tool_result)로 기록된다.
    # 실측(2026-12-08 dt-admin 공연 리스트): 독자가 두 기록을 읽지 못해 이미 답한 선택을 말마다 다시 물었고,
    # 같은 말에서 질문 창으로 답을 받아도 쓰기 보류가 풀리지 않아 세 말 동안 아무것도 고치지 못했다.
    def question_box(self, ask, answer, tool_id="toolu_1"):
        return ({"type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "tool_use", "id": tool_id, "name": "AskUserQuestion",
                     "input": {"questions": [{"question": ask, "header": "선택", "options": []}]}}]}},
                {"type": "user", "message": {"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": tool_id, "content": f'The user answered: "{ask}"="{answer}". Read the answers carefully.'}]}})

    def test_question_box_question_is_sent_and_its_answer_is_a_user_turn(self):
        ask = open_row()["ask"]
        transcript = self.tmp / "t.jsonl"
        other = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_x", "content": "파일 내용"}]}}
        transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in (
            {"type": "user", "message": {"role": "user", "content": TURN}}, *self.question_box(ask, "날짜도 남겨 주세요"), other)) + "\n")
        turns, sent = reader.conversation(str(transcript), "진행")
        self.assertEqual(turns[0], TURN)
        self.assertIn(ask, sent[0])  # 질문 창의 질문은 보낸 글이다
        self.assertIn("날짜도 남겨 주세요", turns[1])  # 답은 사용자 말이다(인용 근거가 된다)
        self.assertNotIn("파일 내용", "\n".join(turns))  # 다른 도구 결과는 사용자 말이 아니다
        self.assertEqual(turns[-1], "진행")
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row()]), ensure_ascii=False))
        (self.root / "work/ask/reader.json").unlink(missing_ok=True)
        self.hook(prompt="진행", transcript=str(transcript))
        self.assertIsNone(self.gate("app.py"))  # 질문 창으로 이미 보인 질문으로 다음 말을 막지 않는다

    def test_question_box_answer_releases_the_hold_in_the_same_turn(self):
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row()]), ensure_ascii=False))
        transcript = self.tmp / "t.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": TURN}}, ensure_ascii=False) + "\n")
        self.hook(transcript=str(transcript))
        self.assertEqual(self.gate("app.py", transcript=str(transcript))["permissionDecision"], "deny")
        with transcript.open("a") as f:  # 같은 말 안에서 질문 창으로 묻고 답을 받았다
            f.write("\n".join(json.dumps(e, ensure_ascii=False) for e in self.question_box(open_row()["ask"], "날짜도 남겨 주세요")) + "\n")
        self.assertIsNone(self.gate("app.py", transcript=str(transcript)))
        self.assertIsNone(self.gate("app.py", tool="Bash", transcript=str(transcript)))
        with transcript.open("a") as f:  # 다음 말에서 새 질문이 생기면 앞 말의 답으로 풀지 않는다
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "다른 화면도 바꿔 주세요"}}, ensure_ascii=False) + "\n")
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row(id="Q9", ask="다른 화면의 날짜도 남길까요?")]), ensure_ascii=False))
        (self.root / "work/ask/reader.json").unlink(missing_ok=True)
        self.hook(prompt="다른 화면도 바꿔 주세요", transcript=str(transcript))
        self.assertEqual(self.gate("app.py", transcript=str(transcript))["permissionDecision"], "deny")

    def test_hold_belongs_to_this_session_and_this_turn(self):
        (self.tmp / "table.json").write_text(json.dumps(table(situations=[open_row()]), ensure_ascii=False))
        self.hook()
        self.assertIsNone(self.gate("app.py", session="other"))  # 같은 저장소의 다른 세션은 막지 않는다
        self.assertIsNone(self.gate("/tmp/outside.txt"))  # 저장소 밖
        self.assertIsNone(self.gate("app.py", AGENT_WORKFLOW_KIT_READER="1"))  # 독자 세션 안
        self.assertIsNone(self.hook(prompt=""))  # 글 없는 말(이미지만 등)도 앞 말의 보류를 지운다
        self.assertIsNone(self.gate("app.py"))
        self.hook()
        (self.root / "work/ask/gate.json").write_text("깨짐")
        self.assertIsNone(self.gate("app.py"))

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
