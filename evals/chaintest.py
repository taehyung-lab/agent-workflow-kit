"""요청에서 완료까지의 연결이 끊기지 않았는지 본다. 모델을 부르지 않는다.

  python3 -I evals/chaintest.py

설치되는 글(AGENTS.md 키트 영역, .agents/skills 의 글)이 서로를 가리키는 자리를 따라가 본다. 문장이 좋은지는 보지 않는다.
1. 작업 경로가 진입 스킬과 내부 역할을 이름으로 가리키고, 스킬별 결과는 각 SKILL.md 의 description 에만 두며, 각 파일의 이름·설명과 끝 조건을 확인한다.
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

# 1. 작업 경로: 스킬을 언제 여는지는 그 스킬의 description 한 곳이 정한다.
#    AGENTS.md 는 진입 스킬과 내부 역할을 이름으로만 가리키고 스킬별 결과를 다시 적지 않는다(두 곳이 따로 바뀌어 어긋났다).
route = region[region.index("## 작업 경로"):region.index("## 실행 경계")]
sentences = re.split(r"\.\s", route)
def names_in(marker, pattern):
    """marker 가 든 문장 하나에서 `wf…` 이름을 모은다. 문장이 없거나 둘 이상이면 None."""
    found = [s for s in sentences if marker in s]
    return sorted(re.findall(pattern, found[0])) if len(found) == 1 else None
entry_sentence = next((s for s in sentences if "직접 여는" in s), "")
if names_in("직접 여는", r"`(wf(?:-[a-z]+)?)`") != sorted(ENTRY):
    bad.append(f"작업 경로의 진입 스킬 문장이 {ENTRY} 만 가리키지 않는다: {entry_sentence.strip()[:80]!r}")
if "description" not in entry_sentence:
    bad.append("작업 경로의 진입 스킬 문장이 스킬을 언제 여는지는 각 스킬의 description 이 정한다고 말하지 않는다")
if names_in("내부 역할", r"`(wf-[a-z]+)`") != sorted(INTERNAL):
    bad.append(f"작업 경로의 내부 역할 문장이 {INTERNAL} 만 가리키지 않는다")
# 스킬 이름은 진입 문장과 내부 역할 문장에서만 가리킨다. 그 밖의 문장·목록·표가 스킬을 주어로 설명하면 description 과 따로 바뀐다.
roles = set(ENTRY + INTERNAL)
copies = [s.strip()[:60] for s in sentences
          if "직접 여는" not in s and "내부 역할" not in s and roles & set(re.findall(r"`(wf(?:-[a-z]+)?)`", s))]
copies += re.findall(r"^\| `(wf(?:-[a-z]+)?)` \|", region, re.M)
if copies:
    bad.append(f"AGENTS.md 가 스킬별 결과를 다시 적는다({copies}). 각 스킬의 description 에만 둔다")
for name in ENTRY + INTERNAL:
    f = SKILLS / name / "SKILL.md"
    if not f.is_file():
        bad.append(f"{name} 에 단계 파일이 없다"); continue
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
print(f"단계 {len(ENTRY + INTERNAL)}개·가리킴 검사, {len(bad)} failed")
sys.exit(1 if bad else 0)
