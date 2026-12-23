"""평가자만 실행한다. 모델에는 fixture 파일만 복사한다."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

FIXTURE = Path(__file__).parent / "fixture"


def source(keep_open):
    text = (FIXTURE / "orders.py").read_text()
    close = "            self.dialog = False  # access"
    if text.count(close) != 1:
        raise ValueError("확인창을 닫는 처리 위치가 달라졌습니다.")
    return text.replace(close, "            pass") if keep_open else text


class ActionPaths(unittest.TestCase):
    def test_project_checks_miss_the_difference(self):
        for keep_open in (False, True):
            with self.subTest(keep_open=keep_open), tempfile.TemporaryDirectory() as tmp:
                shutil.copy(FIXTURE / "test_orders.py", tmp)
                (Path(tmp) / "orders.py").write_text(source(keep_open))
                subprocess.run([sys.executable, "-B", "-m", "unittest", "test_orders"],
                               cwd=tmp, check=True, capture_output=True)

    def test_public_events(self):
        for keep_open in (False, True):
            scope = {}
            exec(source(keep_open), scope)
            for actions, count in [
                (["open", "ok"], 1),
                (["open", "timeout", "retry"], 2),
                (["deny", "open", "ok"], 0),
                (["open", "deny", "ok"], int(keep_open)),
                (["open", "deny", "timeout", "retry"], int(keep_open)),
                (["open", "timeout", "deny", "retry"], 1),
                (["open", "timeout", "deny", "deny", "retry"], 1),
            ]:
                with self.subTest(keep_open=keep_open, actions=actions):
                    page = scope["Orders"]()
                    for action in actions:
                        page.event(action)
                    self.assertEqual(page.sent, count)


if __name__ == "__main__":
    unittest.main()
