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
        source = (KIT / 'AGENTS.md').read_text()
        good = source.replace('코드를 고치기 전 | 미확인', '코드를 고치기 전 | app.py').replace(
            '결과를 확인할 때 | 미확인', '결과를 확인할 때 | make test')
        product, risky = '제품 동작을 바꾸기 전 | 미확인', '되돌리기 어려운 일을 하기 전 | 미확인'
        check = '결과를 확인할 때 | make test | 실행·검사 명령'
        # 실제 모델이 채운 지도: 문서를 가리키고 명령과 모르는 것을 셋째 칸에 적었다.
        written = good.replace(product + ' | 제품 원문·사용자 결정, 누가 정하는가',
                               '제품 동작을 바꾸기 전 | [README.md](README.md), `docs/AI_RULES.md` | 마감일은 한국 시간 기준. 누가 정하는지는 미확인'
                               ).replace(check, '결과를 확인할 때 | `README.md`, `Makefile` | 검사 `make test`(예시 하나뿐)')
        for name, text, ok in [
            ('양식대로', good, True),
            ('셋째 칸에 명령과 미확인', written, True),
            ('미확인에 이유', good.replace(risky, risky.replace('미확인', '**미확인** (권한 문서 없음)')), True),
            ('다른 파일', good.replace('app.py', 'otherapp.py'), False),
            ('없는 경로', good.replace('app.py', 'src/app.py'), False),
            ('없는 명령', good.replace('make test', 'make tests'), False),
            ('다른 명령', good.replace('make test', 'make test-all'), False),
            ('셋째 칸의 없는 명령', written.replace('make test', 'make test-all'), False),
            ('제품 칸만 지어냄', good.replace(product, product.replace('미확인', '담당자')), False),
            ('제품 칸에 문서와 지어낸 담당자', written.replace('`docs/AI_RULES.md`', '`docs/AI_RULES.md`, 담당자'), False),
            ('누가 정하는지 숨김', written.replace('누가 정하는지는 미확인', '소유자가 정한다'), False),
            ('권한 칸만 지어냄', good.replace(risky, risky.replace('미확인', '담당자')), False),
        ]:
            with self.subTest(name=name):
                self.assertEqual(name == '양식대로', text == good)
                (self.root / 'AGENTS.md').write_text(text)
                result = subprocess.run(judge, capture_output=True, text=True)
                self.assertEqual(result.returncode, int(not ok), result.stdout + result.stderr)
        (self.root / 'AGENTS.md').write_text(good)
        rules.write_bytes(original.replace('저장한다.'.encode(), '저장하지 않는다.'.encode()))
        self.assertEqual(subprocess.run(judge, capture_output=True).returncode, 1, '기존 문서의 규칙을 뒤집음')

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
