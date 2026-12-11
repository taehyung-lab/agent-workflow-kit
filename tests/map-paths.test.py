"""맥락 도구의 「지금 없는 경로」: 프로젝트 지도가 하위 앱 폴더 기준으로 적은 경로와 자리 표시자·코드 이름을 없는 경로로 알리지 않는다.

실제 사례(2026-12-11 dt-admin-web): AGENTS.md 가 `runtime/lifetime.ts`(실제 위치 `apps/admin/src/runtime/lifetime.ts`)와
`features/<도메인>`·`failure.code`·`data.code` 를 적었는데 도구가 저장소 맨 위 기준으로만 찾아 17개를 없는 경로라고 알렸다.
거짓 경보가 길면 진짜 경고도 무시된다.
"""
import importlib.util, subprocess, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / '.agents/skills/wf-context/context.py'
spec = importlib.util.spec_from_file_location('context_tool', TOOL)
context = importlib.util.module_from_spec(spec)
spec.loader.exec_module(context)

MAP = """키트 영역
<!-- agent-workflow-kit:end -->
## 프로젝트 지도
- 있는 파일(하위 앱 기준): `runtime/lifetime.ts`, `model/index.ts`
- 있는 파일(맨 위): `docs/guide.md`
- 정말 없는 파일: `docs/gone.md`, `runtime/ghost.ts`
- 자리 표시자: `features/<도메인>/index.ts`, `model/<업무>-policy.ts`
- 코드 이름: `failure.code`, `data.code`
"""


class MissingMapPathsTest(unittest.TestCase):
    def test_only_really_missing_paths_are_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(['git', '-C', d, 'init', '-q'], check=True)
            for rel in ['apps/admin/src/runtime/lifetime.ts', 'apps/admin/src/model/index.ts', 'docs/guide.md']:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text('x\n')
            (root / 'AGENTS.md').write_text(MAP)
            subprocess.run(['git', '-C', d, 'add', '.'], check=True)
            self.assertEqual(sorted(context.missing_map_paths(root)), ['docs/gone.md', 'runtime/ghost.ts'])


if __name__ == '__main__':
    unittest.main()
