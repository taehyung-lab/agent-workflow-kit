"""독립 검토 입력이 요구 확인의 흐름 표(work/ask/table.json)를 기준으로 삼는지 본다.

2026-11-26 접근권한 재현(f2·k1): 1.5 기준으로 '이름만 고쳐 저장하면 등록만 보낸다'로 정한 줄을, 구현자가 '조회도 보낸다'로 바꾸고
그 결과로 검사를 고쳤다. 검토자는 구현자가 고른 증거만 받아 통과시켰다.
→ 확정 줄은 검토자의 필수 조건이 되고, 일반 승인으로 보낸 추천이 아닌 결과를 고른 줄·답 앞에 보낸 글에 질문이 없는 줄·원문에 없는 답은
검토 전에 돌려보낸다. 다른 요청의 표는 쓰지 않는다. 정할 것·안 본 것 줄은 완료 판정의 대기·미확인이 된다.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

VERIFY = Path(__file__).resolve().parent.parent / ".agents/skills/wf-verify/verify.py"

REQUEST = "3차인증카드 규칙도 1.5와 같게 넣어주세요."
QUESTION = "이름만 고쳐 저장할 때 조회도 보낼까요?"
SENT = [f"표를 보여 드립니다. {QUESTION} 선택지는 등록만, 등록과 조회입니다. 추천: 등록만(1.5 와 같음)."]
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

    def prepare(self, *rows, request=REQUEST, sent=SENT):
        table = {"request": request, "sent": sent, "rows": list(rows)}
        (self.root / "work/ask/table.json").write_text(json.dumps(table, ensure_ascii=False))
        r = subprocess.run([sys.executable, str(VERIFY), "prepare", "--request", "work/req1.txt", "--request", "work/req2.txt", "--base", self.base],
                           cwd=self.root, capture_output=True, text=True)
        return r, json.loads(r.stdout.strip().splitlines()[-1])

    def test_answers_that_do_not_follow_the_conversation_are_returned(self):
        option_only = [f"표를 보여 드립니다. {QUESTION} 선택지는 등록만, 등록과 조회입니다."]
        cases = {
            "추천이 아닌 결과": (dict(ANSWERED, result="등록과 조회"), SENT),
            "추천을 바꿔 적음": (dict(ANSWERED, result="등록과 조회", recommended="등록과 조회"), SENT),
            "추천이 보낸 글과 다름": (dict(ANSWERED), [f"{QUESTION} 선택지는 등록만, 등록과 조회입니다. 추천: 등록과 조회."]),
            "선택지로만 나온 결과": (ANSWERED, option_only),
            "보낸 글에 질문 없음": (ANSWERED, ["표를 보여 드립니다. 추천대로 진행할까요? 추천: 등록만."]),
            "빈 질문": (dict(ANSWERED, asked="  "), SENT),
            "빈 답 인용": (dict(ANSWERED, basis={"kind": "답", "quote": ""}), SENT),
            "원문에 없는 답": (dict(ANSWERED, basis={"kind": "답", "quote": "등록만 보내 주세요"}), SENT),
            "답 턴 없음": ({k: v for k, v in ANSWERED.items() if k != "answer_turn"}, SENT),
        }
        for name, (row, sent) in cases.items():
            with self.subTest(name):
                r, result = self.prepare(row, sent=sent)
                self.assertEqual(result.get("state"), "returned", name + r.stdout + r.stderr)

    def test_generic_approval_of_sent_recommendation_is_ready(self):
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

    def test_representative_record_header_is_not_part_of_the_user_turn(self):
        sys.path.insert(0, str(VERIFY.parent))
        import verify
        self.assertEqual(verify._user_turn(f"(작업 지도 `## 기준` 에 옮겨 둔 요청 원문)\n{REQUEST}"), REQUEST)

    def test_settled_row_becomes_required_condition(self):
        r, result = self.prepare(ROW)
        self.assertEqual(result.get("state"), "ready", r.stdout + r.stderr)
        required = json.loads((Path(result["kept"]) / "pending.json").read_text())["required"]
        self.assertIn("R1", required)
        self.assertIn("확정 결과 \"등록만\"", Path(result["prompt_file"]).read_text())

    def test_open_rows_are_pending_and_unconfirmed(self):
        r, result = self.prepare(ROW, dict(ROW, id="g", state="정할 것"), dict(ROW, id="h", state="안 본 것"))
        pending = json.loads((Path(result["kept"]) / "pending.json").read_text())
        self.assertIn("표 g", pending["open_decisions"], r.stdout + r.stderr)
        self.assertIn("표 h", pending["unconfirmed"])
        self.assertNotIn("표 g", pending["required"])


if __name__ == "__main__":
    unittest.main()
