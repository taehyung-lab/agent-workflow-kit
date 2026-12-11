"""독립 검토 입력이 요구 확인의 흐름 표(work/ask/table.json)를 기준으로 삼는지 본다.

2026-11-26 접근권한 재현(f2·k1): 1.5 기준으로 '이름만 고쳐 저장하면 등록만 보낸다'로 정한 줄을, 구현자가 '조회도 보낸다'로 바꾸고
그 결과로 검사를 고쳤다. 검토자는 구현자가 고른 증거만 받아 통과시켰다.
→ 확정 줄은 검토자의 필수 조건이 되고, '진행해주세요' 같은 일반 승인으로 기준 결과를 바꾼 줄과 묻지 않은 줄을 답으로 정한 줄은
검토 전에 돌려보낸다. 정할 것·안 본 것 줄은 완료 판정의 대기·미확인이 된다.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

VERIFY = Path(__file__).resolve().parent.parent / ".agents/skills/wf-verify/verify.py"

ROW = {"id": "f", "operation": "등록만 저장된 권한의 이름만 고쳐 저장", "result": "등록만", "state": "확정",
       "basis": {"kind": "기준", "quote": "3차인증카드 규칙도 1.5와 같게 넣어주세요.", "where": "v1.5 submit"},
       "reference": "등록만"}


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
        (self.root / "work/req1.txt").write_text("3차인증카드 규칙도 1.5와 같게 넣어주세요.\n")
        (self.root / "work/req2.txt").write_text("진행해주세요\n")

    def prepare(self, *rows):
        (self.root / "work/ask/table.json").write_text(json.dumps({"rows": list(rows)}, ensure_ascii=False))
        r = subprocess.run([sys.executable, str(VERIFY), "prepare", "--request", "work/req1.txt", "--request", "work/req2.txt", "--base", self.base],
                           cwd=self.root, capture_output=True, text=True)
        return r, json.loads(r.stdout.strip().splitlines()[-1])

    def test_generic_approval_that_changes_reference_result_is_returned(self):
        flipped = dict(ROW, result="등록과 조회", basis={"kind": "답", "quote": "진행해주세요"}, asked="저장할 때 조회도 보낼까요?")
        r, result = self.prepare(flipped)
        self.assertEqual(result.get("state"), "returned", r.stdout + r.stderr)
        self.assertIn("일반 승인", result.get("reason", ""))

    def test_answer_on_a_row_never_asked_is_returned(self):
        r, result = self.prepare(dict(ROW, basis={"kind": "답", "quote": "등록만 보내 주세요"}))
        self.assertEqual(result.get("state"), "returned", r.stdout + r.stderr)
        self.assertIn("묻지 않은 줄", result.get("reason", ""))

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
