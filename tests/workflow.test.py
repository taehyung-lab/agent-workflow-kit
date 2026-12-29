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
        for role in ("wf-design", "wf-review"):
            guide = self.root / f".agents/skills/{role}/SKILL.md"
            body = guide.read_text()
            link = "(../wf-improve/criteria.md)"
            with self.subTest(role=role):
                self.assertIn(link, body)
                broken = body.replace(link, "(../wf/changes.md)")
                if role == "wf-review":
                    broken = broken.replace("## 검토자 기준", "[다른 절]" + link + "\n## 검토자 기준")
                guide.write_text(broken)
                result = subprocess.run([sys.executable, '-I', str(self.root / 'evals/chaintest.py')],
                                        capture_output=True, text=True)
                guide.write_text(body)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"{role} 에서 wf-improve/criteria.md", result.stdout)
        entry = self.root / 'AGENTS.md'
        source = entry.read_text()
        for fault in ('[wf](.agents/skills/wf/SKILL.md)', '[wf-review](.agents/skills/wf-review/SKILL.md)'):
            with self.subTest(link=fault):
                self.assertIn(fault, source)
                entry.write_text(source.replace(fault, '담당'))
                result = subprocess.run([sys.executable, '-I', str(self.root / 'evals/chaintest.py')],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1)
            entry.write_text(source)
        original = wf.read_text()
        for name, body in [
            ('정상', original),
            ('중앙 작업 기준 오연결', original.replace('../../../AGENTS.md', '../../../README.md')),
            ('설명 뒤 임의 정책 질문', original.replace('현재 동작과 근거만 답한다.', '새 정책을 정해 달라고 묻는다.')),
            ('변경을 설명으로 대체', original.replace('요청한 변경을 설명만으로 끝내지 않는다.', '이미 되면 변경하지 않는다.')),
            ('역할 교환', original.replace('wf-define', 'TEMP').replace('wf-review', 'wf-define').replace('TEMP', 'wf-review')),
            ('추천 뒤 실행', original.replace('추천에서 끝낸다', '추천 뒤 바로 구현한다')),
            ('묻지 않고 만들기', original.replace('있으면 묻고 끝낸다. 없으면 이어서', '있어도 묻지 않고 이어서')),
            ('묻는 갈래 삭제', original.replace('미결정이면 먼저 묻는다.', '')),
            ('원인에서 구현으로 직행', original.replace('wf-define으로 다음 조작의 결과까지 대조한다.', '바로 고친다.')),
            ('보고 뒤 수정', original.replace('보고에서 끝낸다.', '보고에서 끝낸다. 이어서 고친다.')),
            ('행 삭제', original.replace('| 요구만 정리한다 | wf-define | 정리에서 끝낸다. |\n', '')),
            ('변경 비교 연결 누락', original.replace('[변경 비교](changes.md)', '변경 비교')),
            ('사용처 탐색 연결 누락', original.replace('[처음 예상한 영향 밖](../wf-improve/criteria.md)', '처음 예상한 영향 밖')),
            ('지킬 결과 누락', original.replace('**KEEP**', '')),
            ('설계부터 시작', original.replace('**WHY**', 'TEMP').replace('**HOW**', '**WHY**').replace('TEMP', '**HOW**')),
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
