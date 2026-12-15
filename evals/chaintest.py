"""요청에서 완료까지의 연결이 끊기지 않았는지 본다. 모델을 부르지 않는다.

  python3 -I evals/chaintest.py

설치되는 글(AGENTS.md 키트 영역, .agents/skills 의 글)이 서로를 가리키는 자리를 따라가 본다. 문장이 좋은지는 보지 않는다.
1. 작업 경로의 진입점과 내부 역할을 구별하고 각 파일의 이름·설명과 끝 조건을 확인한다.
3. 가리킴: 글 속의 링크·`wf-…` 이름·"기본 N"·「절 이름」이 실제 파일·단계·번호·제목에 닿는다.
"""
import re, sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
SKILLS = KIT / ".agents/skills"
ENTRY = ["wf", "wf-define", "wf-improve", "wf-design", "wf-review"]
INTERNAL = ["wf-build", "wf-verify"]
bad = []
installed = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
if installed != set(ENTRY + INTERNAL):
    bad.append(f"설치 역할 차이: {installed ^ set(ENTRY + INTERNAL)}")
agents = (KIT / "AGENTS.md").read_text(encoding="utf-8")
region = agents[agents.index("<!-- agent-workflow-kit:begin -->"):agents.index("<!-- agent-workflow-kit:end -->")]
texts = {"AGENTS.md": region}
for f in sorted(SKILLS.rglob("*.md")):
    texts[f.relative_to(SKILLS).as_posix()] = f.read_text(encoding="utf-8")

# 1. 단계 표
rows = []
public, _, internal = region.partition("| 내부 역할 |")
for section, expected in [(public, ENTRY), (internal, INTERNAL)]:
    found = re.findall(r"^\| `([a-z-]+)` \| ([^|]+) \|$", section, re.M)
    if [name for name, _ in found] != expected:
        bad.append(f"작업 경로 표 불일치: {expected} 예상, {found} 확인")
    rows.extend(found)
for name, end in rows:
    f = SKILLS / name / "SKILL.md"
    if not f.is_file():
        bad.append(f"단계 표의 {name} 에 단계 파일이 없다"); continue
    t = f.read_text(encoding="utf-8")
    # 키트는 이름과 설명을 머리말에 한 줄씩 둔다. 본문의 예시는 인식하지 않는다.
    header = re.match(r"---\n(.*?)\n---(?:\n|$)", t, re.S)
    if not header:
        bad.append(f"{name}/SKILL.md 머리말이 없다")
        continue
    fields = header.group(1).splitlines()
    if f"name: {name}" not in fields:
        bad.append(f"{name}/SKILL.md 의 name 이 폴더 이름과 다르다")
    descriptions = [line.removeprefix("description: ").strip() for line in fields
                    if line.startswith("description: ")]
    if len(descriptions) != 1 or not descriptions[0].strip(" '\"") or descriptions[0].startswith("#"):
        bad.append(f"{name}/SKILL.md 머리말에 비어 있지 않은 description 한 줄이 필요하다")
    if "## 끝 조건" not in t:
        bad.append(f"{name}/SKILL.md 에 끝 조건 절이 없다")
    if not end.strip():
        bad.append(f"단계 표의 {name} 에 끝 조건이 없다")

# 고정 문구의 존재는 행동을 증명하지 않는다. 책임의 실행 연결은 tests/work.test.py와
# flowtest.py, 모델의 요구 발견은 goalflow가 확인한다. 여기서는 실제 링크만 검사한다.
# 3. 가리킴
basics = set(re.findall(r"^(\d)\. ", region, re.M))
headings = set()
for f in [KIT / "AGENTS.md", KIT / "README.md", *SKILLS.rglob("*.md"), *(KIT / "docs").glob("*.md"), *(KIT / "evals").glob("*.md")]:
    headings.update(h.strip() for h in re.findall(r"^#+ (.+)$", f.read_text(encoding="utf-8"), re.M))
referring = dict(texts)
referring["README.md"] = (KIT / "README.md").read_text(encoding="utf-8")
for name, text in referring.items():
    base = KIT if name in ("AGENTS.md", "README.md") else (SKILLS / name).parent
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
        if not re.match(r"[a-z]+://", target) and not (base / target).exists():
            bad.append(f"{name}: 링크 {target} 가 없는 파일을 가리킨다")
    for stage in set(re.findall(r"`(wf|wf-[a-z]+|restate|improve|review)`", text)):
        if not (SKILLS / stage).is_dir():
            bad.append(f"{name}: 없는 단계 {stage} 를 가리킨다")
    for n in set(re.findall(r"기본 (\d)", text)):
        if n not in basics:
            bad.append(f"{name}: 없는 기본 규칙 번호 {n} 을 가리킨다")
    for title in set(re.findall(r"「([^」]+)」", text)):
        if not any(h == title or h.startswith(title) for h in headings):
            bad.append(f"{name}: 「{title}」 이라는 제목의 절이 없다")

for b in bad:
    print("FAIL " + b)
print(f"단계 {len(rows)}개·가리킴 검사, {len(bad)} failed")
sys.exit(1 if bad else 0)
