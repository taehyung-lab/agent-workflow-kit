"""모델 없이 예매 사례의 현재 계약과 대표 오류 사본을 대조한다."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixture"


class ImprovementScenarios(unittest.TestCase):
    def check_fixture(self, old=None, new=None, failed=None, error=None):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            for file in FIXTURE.glob("*.py"):
                shutil.copy(file, project)
            shutil.copy(FIXTURE.parent / "retry.py", project / "test_retry.py")
            path = project / "booking.py"
            if old:
                source = path.read_text()
                self.assertIn(old, source)
                path.write_text(source.replace(old, new, 1))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover"],
                                    cwd=project, capture_output=True, text=True)
            self.assertIn("Ran 4 tests", result.stderr)
            if failed:
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(("ERROR: " if error else "FAIL: ") + failed, result.stderr)
                self.assertIn(error or "AssertionError", result.stderr)
                if not error:
                    self.assertNotIn("ERROR:", result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_current_contract(self):
        self.check_fixture()

    def test_screen_keeps_unnecessary_reason(self):
        self.check_fixture('return (status, None)', 'return (status, reason)',
                           'test_ticket_rules_on_both_screens')

    def test_unused_reason_must_not_be_read(self):
        self.check_fixture('status = selection.strip()', 'status = selection.strip()\n    reason = reason.strip()',
                           'test_ticket_rules_on_both_screens', error='AttributeError')

    def test_inconsistent_outlet_names(self):
        self.check_fixture('return outlet_options(rows)', 'return []',
                           'test_outlet_names_on_both_screens')

    def test_resending_successes(self):
        self.check_fixture('if saved[key] != value:', 'if True:',
                           'test_retry_with_and_without_new_edits')

    def test_retrying_reverted_failure(self):
        self.check_fixture("""if saved[key] != value:
            if send(key, value):
                saved[key] = value
            else:
                failed.append(key)""", """if saved[key] != value or key in getattr(send, "retry", set()):
            send.retry = getattr(send, "retry", set())
            if send(key, value):
                send.retry.discard(key)
                saved[key] = value
            else:
                send.retry.add(key)
                failed.append(key)""", "test_reverting_after_partial_save")

    def test_skipping_reedited_ticket(self):
        # 오류 사본은 성공한 항목의 값이 아니라 항목 이름만 기억한다.
        self.check_fixture('if send(key, value):', """if key in getattr(send, "done", set()):
                continue
            if send(key, value):
                send.done = getattr(send, "done", set()) | {key}""",
                           'test_retry_with_and_without_new_edits')


if __name__ == "__main__":
    unittest.main()
