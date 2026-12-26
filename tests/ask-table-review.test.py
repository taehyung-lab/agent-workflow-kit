"""독립 검토 입력이 요구 확인의 흐름 표(work/ask/table.json)를 기준으로 삼는지 본다.

2026-11-26 접근권한 재현(f2·k1): 1.5 기준으로 '이름만 고쳐 저장하면 등록만 보낸다'로 정한 줄을, 구현자가 '조회도 보낸다'로 바꾸고
그 결과로 검사를 고쳤다. 검토자는 구현자가 고른 증거만 받아 통과시켰다.
→ 확정 줄은 검토자의 필수 조건이 되고, 기준 결과나 추천이 아닌 결과를 일반 승인으로 고른 줄·질문도 직접 명시한 결과도 없는 줄·사용자 말에 없는 답은
검토 전에 돌려보낸다. 다른 요청의 표는 쓰지 않는다. 정할 것·안 본 것 줄은 완료 판정의 대기·미확인이 된다.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

VERIFY = Path(__file__).resolve().parent.parent / ".agents/skills/wf-review/verify.py"

REQUEST = "3차인증카드 규칙도 1.5와 같게 넣어주세요."
QUESTION = "이름만 고쳐 저장할 때 조회도 보낼까요?"
ROW = {"id": "f", "operation": "등록만 저장된 권한의 이름만 고쳐 저장", "result": "등록만", "state": "확정",
       "basis": {"kind": "기준", "quote": REQUEST, "where": "v1.5 submit"}, "reference": "등록만"}
ANSWERED = dict(ROW, basis={"kind": "답", "quote": "진행해주세요"}, answer_turn=2, asked=QUESTION, recommended="등록만")


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


class AskTableReviewTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        git(self.root, "init", "-q")
        (self.root / "app.py").write_text("SAVE = ['CREATE']\n")
        git(self.root, "add", "-A"); git(self.root, "-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-qm", "base")
        self.base = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        (self.root / "app.py").write_text("SAVE = ['CREATE', 'READ']\n")
        (self.root / "work/ask").mkdir(parents=True)
        (self.root / "work/req1.txt").write_text(REQUEST + "\n")
        (self.root / "work/req2.txt").write_text("진행해주세요\n")

    def prepare(self, *rows, request=REQUEST, root=None):
        table = {"request": request, "rows": list(rows)}
        if root is not None:
            table["root"] = root
        (self.root / "work/ask/table.json").write_text(json.dumps(table, ensure_ascii=False))
        r = subprocess.run([sys.executable, str(VERIFY), "prepare", "--request", "work/req1.txt", "--request", "work/req2.txt", "--base", self.base],
                           cwd=self.root, capture_output=True, text=True)
        return r, json.loads(r.stdout.strip().splitlines()[-1])

    def test_answers_that_do_not_match_the_user_turns_are_returned(self):
        cases = {
            "기준 결과를 일반 승인으로 바꿈": dict(ANSWERED, result="등록과 조회", recommended="등록과 조회"),
            "추천이 아닌 결과를 일반 승인으로": dict(ANSWERED, reference=None, result="등록과 조회"),
            "질문 없음": dict(ANSWERED, asked="  "),
            "빈 답 인용": dict(ANSWERED, basis={"kind": "답", "quote": ""}),
            "사용자 말에 없는 답": dict(ANSWERED, basis={"kind": "답", "quote": "등록만 보내 주세요"}),
            "첫 요청을 답으로": dict(ANSWERED, answer_turn=1, basis={"kind": "답", "quote": REQUEST}),
            "답 턴 없음": {k: v for k, v in ANSWERED.items() if k != "answer_turn"},
        }
        for name, row in cases.items():
            with self.subTest(name):
                r, result = self.prepare(row)
                self.assertEqual(result.get("state"), "returned", name + r.stdout + r.stderr)

    def test_volunteered_result_in_same_reply_reaches_review_without_inventing_question(self):
        extra = "저장된 초안은 그대로 둡니다."
        answer = "그룹을 고를 때의 현재 명단으로 해 주세요. " + extra
        (self.root / "work/req2.txt").write_text(answer)
        user_result = dict(ROW, id="draft", operation="명단 변경 뒤 저장된 초안 열기",
                           result=extra, basis={"kind": "답", "quote": extra}, answer_turn=2)
        selection = dict(user_result, id="members", operation="그룹 선택", result="선택 시점 명단",
                         asked="언제의 명단을 쓸까요?", basis={"kind": "답", "quote": answer})
        r, result = self.prepare(selection, user_result)
        self.assertEqual(result["state"], "ready", r.stdout + r.stderr)
        prompt = Path(result["prompt_file"]).read_text()
        self.assertIn("R2 요구 표 draft", prompt)
        self.assertIn("직접 명시", prompt)
        for change in [dict(result="저장된 초안도 갱신"), dict(answer_turn=3),
                       dict(result="저장된 초안", basis={"kind": "답", "quote": "저장된 초안"}),
                       dict(result="그대로", basis={"kind": "답", "quote": "그대로"})]:
            with self.subTest(change=change):
                _, result = self.prepare(selection, dict(user_result, **change))
                self.assertEqual(result["state"], "returned")

    def test_short_choice_and_exclusion_in_one_reply(self):
        exclusion = "수정 화면은 제외해 주세요."
        excluded = dict(ROW, id="edit", operation="수정", state="답으로 제외", result="수정 제외",
                        basis={"kind": "답", "quote": exclusion}, answer_turn=2)
        for choice in ("할인액.", "할인액을 올려 주세요.", "1번"):
            with self.subTest(choice=choice):
                (self.root / "work/req2.txt").write_text(choice + " " + exclusion)
                picked = dict(ROW, operation="할인 기준 선택", result="할인액에 올림", reference=None,
                              asked="1번 할인액, 2번 결제액 중 어디에 올림을 적용할까요?",
                              basis={"kind": "답", "quote": choice}, answer_turn=2)
                _, result = self.prepare(picked, excluded)
                self.assertEqual(result["state"], "ready")
        for assent in ("네", "진행해주세요", "추천으로 진행", "okay"):
            with self.subTest(assent=assent):
                (self.root / "work/req2.txt").write_text(assent)
                _, result = self.prepare(dict(picked, basis={"kind": "답", "quote": assent}))
                self.assertEqual(result["state"], "returned")

    def test_generic_approval_of_the_recommendation_is_ready(self):
        r, result = self.prepare(ANSWERED)
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)

    def test_table_of_another_request_is_not_used(self):
        # 새 요청이 예전 요청을 인용해도 그 표는 이번 작업의 것이 아니다
        (self.root / "work/req1.txt").write_text(f"푸터 문구를 바꿔 주세요. 참고로 지난번 요청은 \"{REQUEST}\" 였습니다.\n")
        r, result = self.prepare(ROW)
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
        required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
        self.assertNotIn("R1", required)
        self.assertIn("다른 요청의 표", result.get("ask_table", ""))

    def test_skill_call_prefix_is_the_same_request(self):
        # 2026-12-11 v5 실행: 첫 말은 '/wf …'(Codex '$wf …')인데 Claude 는 접두어를 떼고, Codex 는 붙여 표에 적었다.
        # 같은 요청의 표가 '다른 요청의 표'로 버려지면 확정 줄이 검토 조건에서 소리 없이 빠진다.
        for said, recorded in [(f"/wf {REQUEST}", REQUEST), (f"$wf {REQUEST}", f"$wf {REQUEST}"), (REQUEST, f"/wf {REQUEST}")]:
            with self.subTest(said=said, recorded=recorded):
                (self.root / "work/req1.txt").write_text(said + "\n")
                r, result = self.prepare(ROW, request=recorded)
                self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
                required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
                self.assertIn("R1", required, result.get("ask_table", ""))

    def test_map_copy_of_the_request_is_not_a_user_turn(self):
        # 대표 기록은 첫 원문을 앞에 한 번 더 둔다: 그 사본을 턴으로 세면 2번째 사용자 말의 답이 어긋난다
        sys.path.insert(0, str(VERIFY.parent))
        import verify
        (self.root / "work/ask/table.json").write_text(json.dumps({"request": REQUEST, "rows": [ANSWERED]}, ensure_ascii=False))
        reader = type("Inputs", (), {"read": lambda self, path, role: Path(path).read_text()})()
        requests = [f"(작업 지도 `## 기준` 에 옮겨 둔 요청 원문)\n{REQUEST}", REQUEST, "진행해주세요"]
        lines, flips, _, _, note = verify.ask_table_conditions(self.root, reader, set(), requests)
        self.assertEqual((flips, note), ([], None))
        self.assertEqual(len(lines), 1)
        lines, flips, _, _, note = verify.ask_table_conditions(self.root, reader, set(), requests[:1])
        self.assertEqual(len(flips), 1)  # 사본만 있으면 첫 턴으로 쓰고, 답할 2번째 말이 없어 돌려보낸다

    def test_exclusion_requires_the_users_words_and_survives_handoff(self):
        answer = "조회는 이번 범위에서 제외해 주세요"
        (self.root / "work/req2.txt").write_text(answer)
        excluded = dict(ROW, id="g", state="답으로 제외", result="조회 변경 제외",
                        basis={"kind": "답", "quote": answer}, answer_turn=2)
        r, result = self.prepare(ROW, excluded)
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
        prompt = Path(result["prompt_file"]).read_text()
        self.assertIn("R2 요구 표 g", prompt)
        self.assertIn("조회 변경 제외", prompt)

    def test_rejects_inferred_exclusion(self):
        for kind, quote in [("코드", "기존 유지"), ("답", "수정은 빼 주세요"), ("답", "진행해주세요")]:
            with self.subTest(kind=kind, quote=quote):
                row = dict(ROW, id="g", state="답으로 제외", answer_turn=2,
                           basis={"kind": kind, "quote": quote})
                r, result = self.prepare(ROW, row)
                self.assertEqual(result.get("state"), "returned", r.stdout[:120] + r.stderr)

    def test_scene_must_identify_action_result_and_source(self):
        original = dict(ROW, basis={"kind": "요청", "quote": REQUEST})
        self.assertEqual(self.prepare(original)[1]["state"], "ready")
        for change in ({"operation": " "}, {"result": ""}, {"basis": {}},
                       {"basis": {"kind": "요청", "quote": "다른 화면은 제외합니다."}},
                       {"basis": {"kind": "코드"}}, {"basis": {"kind": "추정", "quote": REQUEST}}):
            with self.subTest(change=change):
                self.assertEqual(self.prepare(dict(original, **change))[1]["state"], "returned")

    def test_unreadable_scene_cannot_disappear_from_review(self):
        for rows in ([], [ROW, None]):
            with self.subTest(rows=rows):
                self.assertEqual(self.prepare(*rows)[1]["state"], "returned")

    def test_observation_and_decision_reach_review_separately(self):
        current = dict(ROW, basis={"kind": "코드", "where": "app.py:1"})
        _, result = self.prepare(current)
        self.assertEqual(result["state"], "ready")
        prompt = Path(result["prompt_file"]).read_text()
        self.assertIn("app.py:1", prompt)
        self.assertIn("현재 동작", prompt)
        self.assertIn("적용 범위", prompt)

    def test_settled_row_becomes_required_condition(self):
        r, result = self.prepare(ROW)
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
        required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
        self.assertIn("R1", required)
        self.assertIn("확정 결과 \"등록만\"", Path(result["prompt_file"]).read_text())

    def test_root_becomes_the_first_required_condition(self):
        # 요구 확인이 정한 뿌리(사용자가 왜 이 말을 했는지 한 줄)는 확정 줄과 같이 검토가 구현을 대조하는 필수 조건이다
        r, result = self.prepare(ROW, root="1.5와 같은 권한 규칙을 3차인증카드에도 적용하고 싶다")
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
        required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
        self.assertEqual([c for c in required if c.startswith("R")], ["R1", "R2"], required)
        prompt = Path(result["prompt_file"]).read_text()
        self.assertIn("R1 요구의 뿌리", prompt)  # 확정 줄보다 앞선다
        self.assertIn("3차인증카드에도 적용하고 싶다", prompt)

    def test_table_without_root_or_with_blank_root_is_still_read(self):
        # 옛 표(root 없음)는 계속 읽는다: 뿌리 조건만 없고 확정 줄은 R1 그대로다
        for root in (None, "", "   "):
            with self.subTest(root=root):
                r, result = self.prepare(ROW, root=root)
                self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
                required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
                self.assertEqual([c for c in required if c.startswith("R")], ["R1"], required)
                self.assertNotIn("요구의 뿌리", Path(result["prompt_file"]).read_text())

    def test_open_rows_are_pending_and_unconfirmed(self):
        r, result = self.prepare(ROW, dict(ROW, id="g", state="정할 것"), dict(ROW, id="h", state="안 본 것"))
        pending = json.loads((Path(result["kept"]) / "pending.json").read_text())
        self.assertIn("표 g", pending["open_decisions"], r.stdout + r.stderr)
        self.assertIn("표 h", pending["unconfirmed"])
        self.assertNotIn("표 g", pending["required"])


if __name__ == "__main__":
    unittest.main()
