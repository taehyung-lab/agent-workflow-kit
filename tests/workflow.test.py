"""wf 선택표의 담당 역할과 끝나는 곳을 망가뜨린 임시 사본을 비교한다."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[1]


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_route_mutations(self):
        for folder in ('.agents/skills', 'docs', 'evals'):
            shutil.copytree(KIT / folder, self.root / folder,
                            ignore=shutil.ignore_patterns('results', 'cases', 'holdout', '__pycache__'))
        for file in ('AGENTS.md', 'README.md', 'entry.md', 'CHANGELOG.md'):
            shutil.copy2(KIT / file, self.root)
        wf = self.root / '.agents/skills/wf/SKILL.md'
        original = wf.read_text()
        for name, body in [
            ('정상', original),
            ('역할 교환', original.replace('wf-define', 'TEMP').replace('wf-review', 'wf-define').replace('TEMP', 'wf-review')),
            ('추천 뒤 실행', original.replace('추천에서 끝낸다', '추천 뒤 바로 구현한다')),
            ('묻지 않고 만들기', original.replace('전부 한 번에 묻고 기다린다', '묻지 않고 바로 만든다')),
            ('묻는 갈래 삭제', original.replace('뺄 수 없거나 뜻이 갈리는 결과는 전부 한 번에 묻고 기다린다.', '')),
            ('고장 조사 뒤 성급한 실행', original.replace('원인과 함께 움직인 건을 가지고 wf-define에서 구현 범위를 정한다.', '곧바로 고친다.')),
            ('보고 뒤 수정', original.replace('보고에서 끝낸다.', '보고에서 끝낸다. 이어서 고친다.')),
            ('행 삭제', original.replace('| 요구만 정리한다 | wf-define | 정리에서 끝낸다. |\n', '')),
            ('변경 비교 연결 누락', original.replace('[변경 비교](changes.md)', '변경 비교')),
            ('링크 삭제', original.replace('[wf-define](../wf-define/SKILL.md)', '요구 정리')),
        ]:
            with self.subTest(name=name):
                if name != '정상':
                    self.assertNotEqual(original, body)
                wf.write_text(body)
                result = subprocess.run([sys.executable, '-I', str(self.root / 'evals/chaintest.py')],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, int(name != '정상'), result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
