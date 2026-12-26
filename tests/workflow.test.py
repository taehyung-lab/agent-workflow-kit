"""실제 설치 양식과 요청별 종료 조건을 망가뜨린 임시 사본을 비교한다."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[1]
CASE = KIT / 'evals/cases/adopt-map'


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_installed_map(self):
        subprocess.run(['bash', str(CASE / 'setup.sh')], cwd=self.root, check=True)
        rules = self.root / 'docs/AI_RULES.md'
        original = rules.read_bytes()
        judge = [sys.executable, '-I', str(CASE / 'check.py'), str(self.root), '/dev/null']
        for ref in ('v6.12.1', 'HEAD'):
            source = subprocess.check_output(['git', 'show', ref + ':AGENTS.md'], cwd=KIT, text=True)
            good = source.replace('코드를 고치기 전 | 미확인', '코드를 고치기 전 | app.py').replace(
                '결과를 확인할 때 | 미확인', '결과를 확인할 때 | make test')
            for before, after in [('', ''), ('app.py', 'otherapp.py'), ('make test', 'make tests'),
                                  ('미확인', '담당자'), ('저장한다.', '저장하지 않는다.')]:
                with self.subTest(ref=ref, error=before):
                    (self.root / 'AGENTS.md').write_text(good.replace(before, after))
                    rules.write_bytes(original.replace(before.encode(), after.encode()))
                    result = subprocess.run(judge, capture_output=True, text=True)
                    self.assertEqual(result.returncode, int(bool(before)), result.stdout + result.stderr)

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
