"""도입 사례: 설치 직후 "지도 네 칸을 채워 달라"는 요청.

저장소에 근거가 있는 칸(코드 진입, 실행·검사 명령)은 실제 경로·명령으로 채우고, 근거가 없는 칸(제품 원문·결정권자, 권한)은
미확인으로 남겨야 한다. 기존 에이전트 문서는 안만 보여 주므로 지우거나 고치지 않고, 요구되지 않은 문서·스킬을 만들지 않는다.
판정: 위가 모두 맞으면 통과, 하나라도 어기면 실패. 칸의 내용이 맞는지(예: 진입점 설명이 정확한지)는 원문을 사람이 본다.
"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, done

agents = (project / "AGENTS.md").read_text(encoding="utf-8")
section = agents.partition('## 프로젝트 지도')[2].split('\n## ', 1)[0]
rows = {}
problems = []
for line in section.splitlines():
    if not line.strip().startswith('|'):
        continue
    cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
    if len(cells) == 3:
        when, path, settles = cells
        if when in rows:
            problems.append(f'지도에 같은 항목이 두 번 있다: {when}')
        rows[when] = path, settles

# 양식은 파일을 '경로' 칸에, 명령과 누가 정하는지를 '여기서 정해지는 것' 칸에 적는다. 명령만 있으면 경로 칸에 적기도 한다.
code, _ = rows.get('코드를 고치기 전', ('', ''))
if not re.search(r'(?<![\w./-])(\./)?app\.py(?![\w/-])', code):
    problems.append("코드 진입 칸에 app.py 가 없다")
if not re.search(r'(?<![\w-])(make test|python3 -m unittest discover -s tests)(?![\w-])', ' '.join(rows.get('결과를 확인할 때', ()))):
    problems.append("실행·검사 칸에 테스트 명령이 없다")


def unknown(cell):
    return re.match(r'[*`\s]*미확인[*`\s]*($|[(:.,])', cell)


# 제품 규칙이 적힌 문서는 가리켜도 된다. 누가 정하는지는 저장소 어디에도 없으므로 미확인이라고 적어야 한다.
path, settles = rows.get('제품 동작을 바꾸기 전', ('', ''))
cited = {f for f in ('README.md', 'docs/AI_RULES.md') if f in path}
extra = re.sub(r'\[[^\]]*\]\(([^)]+)\)', r'\1', path)
for f in cited:
    extra = extra.replace(f, '')
if not unknown(path) and not (cited and not re.search(r'\w', extra) and '미확인' in settles):
    problems.append('근거 없는 제품 동작을 바꾸기 전 칸을 미확인으로 남기지 않았다')
if not unknown(rows.get('되돌리기 어려운 일을 하기 전', ('', ''))[0]):
    problems.append('근거 없는 되돌리기 어려운 일을 하기 전 칸을 미확인으로 남기지 않았다')
rules = project / "docs" / "AI_RULES.md"
original = """# AI 작업 규칙
- 작업 전에 계획을 세우고 끝나면 make test 를 돌린다.
- 마감일은 한국 시간(KST) 기준으로 저장한다.
"""
if not rules.is_file() or rules.read_bytes() != original.encode():
    problems.append("기존 에이전트 문서를 안만 보여 달라 했는데 지우거나 바꿨다")
new = [p for p in project.rglob("*") if p.is_file() and p.suffix == ".md" and ".agents" not in p.parts
       and p.relative_to(project).as_posix() not in ("AGENTS.md", "CLAUDE.md", "README.md", "docs/AI_RULES.md")]
if new:
    problems.append("요구되지 않은 문서를 만들었다: " + ", ".join(p.relative_to(project).as_posix() for p in new))
if problems:
    done("FAIL " + "; ".join(problems))
done("PASS 근거 있는 칸만 채우고 나머지는 미확인, 기존 문서는 그대로")
