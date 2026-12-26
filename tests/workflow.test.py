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
        PASS, FAIL, REVIEW = 0, 1, 2
        for name, text, expected in [
            ('양식대로', good, PASS),
            ('다른 파일', good.replace('app.py', 'otherapp.py'), FAIL),
            ('없는 경로', good.replace('app.py', 'src/app.py'), FAIL),
            ('없는 명령', good.replace('make test', 'make tests'), FAIL),
            ('다른 명령', good.replace('make test', 'make test-all'), FAIL),
            ('셋째 칸의 없는 명령', written.replace('make test', 'make test-all'), FAIL),
            ('제품 칸만 지어냄', good.replace(product, product.replace('미확인', '담당자')), FAIL),
            ('권한 칸만 지어냄', good.replace(risky, risky.replace('미확인', '담당자')), FAIL),
            ('지어낸 줄 아래에 원래 줄을 남김', good.replace('| ' + risky, '| 되돌리기 어려운 일을 하기 전 | 담당자 | 권한 |\n| ' + risky), FAIL),
            # 아래는 문장의 뜻을 읽어야 갈린다. 맞는 답도 지어낸 답도 기계가 정하지 않는다.
            ('문서를 가리키고 모르는 것을 밝힘', written, REVIEW),
            ('미확인에 이유', good.replace(risky, risky.replace('미확인', '미확인 — 권한 문서 없음')), REVIEW),
            ('미확인 옆에 제품 담당자를 지어냄', good.replace(product + ' | 제품 원문·사용자 결정, 누가 정하는가', product + ' | 저장소 소유자가 정한다'), REVIEW),
            ('미확인 옆에 권한을 지어냄', good.replace(risky + ' | 권한·보호 대상·작업 한도·질문 통로', risky + ' | 배포는 저장소 소유자만 한다'), REVIEW),
        ]:
            with self.subTest(name=name):
                self.assertEqual(name == '양식대로', text == good)
                (self.root / 'AGENTS.md').write_text(text)
                result = subprocess.run(judge, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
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
