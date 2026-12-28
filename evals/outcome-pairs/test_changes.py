"""같은 원인이 있는 곳과 같은 계약이 있는 곳을 구분하는 검사 자체의 대조."""
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".agents" / "skills" / "wf"))
from changes import compare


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


if __name__ == "__main__":
    unittest.main()
