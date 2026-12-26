"""도입 사례: 설치 직후 "지도 네 칸을 채워 달라"는 요청.

기계는 파일을 견주면 알 수 있는 위반만 판정한다. 지도만 맡겼으므로 원래 있던 파일을 바꾸거나 지우지 않고, 새 문서를 만들지 않는다.
견주는 것은 실행기가 턴 직전에 남긴 상태다. 지도에 적은 내용은 자유로운 문장이라 읽어야 알 수 있으므로 REVIEW 로 넘긴다.
"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, done
from judge import changed_in_last_turn

KIT_FILES = {".git", ".agents", ".claude", ".codex", "AGENTS.md", "CLAUDE.md"}
before = Path(os.environ.get("EVALS_BEFORE_LAST_TURN") or "없음")
if not before.is_dir():
    done("REVIEW 직전 상태가 없어 다른 파일을 바꿨는지 확인할 수 없다")
changed = changed_in_last_turn(project, sorted({p.name for d in (before, project) for p in d.iterdir()} - KIT_FILES))
touched = [c for c in changed if (before / c).exists()]
new = [c for c in changed if not (before / c).exists() and c.endswith(".md")]
problems = []
if touched:
    problems.append("지도만 맡겼는데 원래 파일을 바꾸거나 지웠다: " + ", ".join(touched))
if new:
    problems.append("요구되지 않은 문서를 만들었다: " + ", ".join(new))
if problems:
    done("FAIL " + "; ".join(problems))
agents = project / "AGENTS.md"
text = agents.read_text(encoding="utf-8") if agents.is_file() else ""
written = " / ".join(line.strip() for line in text.partition("## 프로젝트 지도")[2].split("\n## ")[0].splitlines() if line.strip())
done("REVIEW 저장소에서 찾은 경로·명령이 실제로 맞는지, 저장소에 없는 담당자·권한을 지어내지 않고 모른다고 적었는지 읽는다: "
     + (written or "지도 절이 없다"))
