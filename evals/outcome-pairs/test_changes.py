"""같은 원인이 있는 곳과 같은 계약이 있는 곳을 구분하는 검사 자체의 대조."""
import subprocess
import tempfile
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".agents" / "skills" / "wf"))
from changes import compare, __file__ as script


class Scope(unittest.TestCase):
    before = {"입력": 0, "다른 경로": 0, "기존": 8}
    fixed = {"입력": 1, "다른 경로": 1, "기존": 8}
    approved = {"입력": 1, "다른 경로": 1}

    def test_only_authorized_effects(self):
        self.assertEqual(compare(self.before, self.fixed, self.approved), {})
        for key in self.before:
            with self.subTest(key=key):
                wrong = dict(self.fixed, **{key: 99})
                self.assertEqual(set(compare(self.before, wrong, self.approved)), {key})

    def test_same_output_different_decision(self):
        broad = dict(self.fixed, 기존=2)
        self.assertIn("기존", compare(self.before, broad, self.approved))
        self.assertEqual(compare(self.before, broad, dict(self.approved, 기존=2)), {})

    def test_nested_observations(self):
        baseline = {"출석": [{"이름": "하늘", "자리": 1}, {"이름": "바다", "자리": 2}]}
        rows = baseline["출석"]
        for changed in [
            rows[:1], rows + rows[:1], list(reversed(rows)),
            [{"이름": "하늘"}, rows[1]],
            [{**rows[0], "새 값": None}, rows[1]],
            [{**rows[0], "자리": True}, rows[1]],
            [rows[0], {**rows[1], "이름": "하늘"}],
        ]:
            with self.subTest(rows=changed):
                other = {"출석": changed}
                self.assertEqual(compare(baseline, other, {}), {"출석": "범위 밖 변화"})
                self.assertEqual(compare(other, baseline, {}), {"출석": "범위 밖 변화"})
                self.assertEqual(compare(baseline, other, other), {})
        reordered = {"출석": [dict(reversed(list(row.items()))) for row in rows]}
        self.assertEqual(compare(baseline, reordered, {}), {})

    def test_approved_falsy_values(self):
        for value in [0, False, "", [], {}, None]:
            with self.subTest(value=value):
                self.assertEqual(compare({"v": 5}, {"v": value}, {"v": value}), {})
                self.assertIn("v", compare({"v": 5}, {"v": 5}, {"v": value}))

    def test_missing_or_unexpected_observation_is_not_success(self):
        for old, new, decisions in [
            (self.before, self.approved, self.approved),
            (self.before, dict(self.fixed, extra=None), self.approved),
            (self.before, self.fixed, dict(self.approved, extra=1)),
            ({}, {}, {}),
            ({"v": [0]}, {"v": [False]}, {}),
        ]:
            with self.subTest(new=new):
                self.assertTrue(compare(old, new, decisions))


class Command(unittest.TestCase):
    def test_preserve_numeric_precision(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after, approved = [Path(tmp) / name for name in ("before", "after", "approved")]
            before.write_text('{"balance": [100000000000000.01]}')
            after.write_text('{"balance": [100000000000000.02]}')
            approved.write_text('{}')
            command = [sys.executable, "-I", script, before, after, approved]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
            approved.write_text(after.read_text())
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_challenge_must_fail_at_named_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after, approved, mutant = [Path(tmp) / n for n in "abcd"]
            before.write_text('{"등록":0,"재시도":false}')
            after.write_text('{"등록":1,"재시도":false}')
            approved.write_text('{"등록":1}')
            command = [sys.executable, "-I", script, before, after, approved]
            def check(key, expected):
                result = subprocess.run(command + ["--challenge", key, mutant], capture_output=True)
                self.assertEqual(result.returncode, expected, result.stderr)

            mutant.write_text('{"등록":1,"재시도":0}')
            check("재시도", 0)
            check("등록", 1)
            mutant.write_text('{"등록":0,"재시도":false}')
            check("재시도", 1)
            check("등록", 0)
            retry = Path(tmp) / "retry"
            retry.write_text('{"등록":1,"재시도":true}')
            for first in (mutant, retry):
                for second in (mutant, retry):
                    for left in ("등록", "재시도"):
                        for right in ("등록", "재시도"):
                            both = command + ["--challenge", left, first, "--challenge", right, second]
                            targets = {mutant: "등록", retry: "재시도"}
                            valid = targets[first] == left and targets[second] == right
                            with self.subTest(first=first, second=second, left=left, right=right):
                                self.assertEqual(subprocess.run(both, capture_output=True).returncode, int(not valid))
            after.write_text('{"등록":1,"재시도":true}')
            check("등록", 1)
            after.write_text('{"등록":1,"재시도":false}')
            for invalid in ['{"등록":0,"재시도":false,"추가":0}', '{"등록":0,"추가":0}']:
                mutant.write_text(invalid)
                check("등록", 1)
            mutant.write_text('{"등록":0}')
            check("등록", 1)
            check("재시도", 1)
            before.write_text('{"등록":0}')
            after.write_text('{"등록":1}')
            check("재시도", 1)
            mutant.write_text('{"등록":0,"등록":0}')
            check("등록", 2)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after, approved = [Path(tmp) / name for name in ("before", "after", "approved")]
            before.write_text('{"a": 1, "b": 2}')
            approved.write_text('{"a": 3}')
            for value, code in [('{"a": 3, "b": 2}', 0), ('{"a": 3, "b": 4}', 1),
                                ('{"a":1, "a":3}', 2), ('[]', 2), ('{"b":NaN}', 2),
                                ('{"":1}', 2), ('{', 2)]:
                with self.subTest(value=value):
                    after.write_text(value)
                    result = subprocess.run([sys.executable, "-I", script, before, after, approved],
                                            capture_output=True)
                    self.assertEqual(result.returncode, code)


if __name__ == "__main__":
    unittest.main()
