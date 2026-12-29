"""요청에서 완료까지의 연결이 끊기지 않았는지 본다. 모델을 부르지 않는다.

  python3 -I evals/chaintest.py

설치되는 글(AGENTS.md 키트 영역, .agents/skills 의 글)이 서로를 가리키는 자리를 따라가 본다. 문장이 좋은지는 보지 않는다.
1. 설치되는 스킬이 정한 다섯이고, 스킬별 결과는 각 SKILL.md 의 description 에만 두며, 각 파일의 이름·설명과 끝 조건을 확인한다.
3. 가리킴: 글 속의 링크·`wf-…` 이름·"기본 N"·「절 이름」이 실제 파일·단계·번호·제목에 닿는다.
"""
import re, sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
SKILLS = KIT / ".agents/skills"
ENTRY = ["wf", "wf-define", "wf-design", "wf-improve", "wf-review"]
bad = []
installed = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
if installed != set(ENTRY):
    bad.append(f"설치 역할 차이: {installed ^ set(ENTRY)}")
agents = (KIT / "AGENTS.md").read_text(encoding="utf-8")
region = agents[agents.index("<!-- agent-workflow-kit:begin -->"):agents.index("<!-- agent-workflow-kit:end -->")]
texts = {"AGENTS.md": region}
for f in sorted(SKILLS.rglob("*.md")):
    texts[f.relative_to(SKILLS).as_posix()] = f.read_text(encoding="utf-8")

# 일반 요청은 메인으로, 필수 검토는 독립 검토자로 연결한다.
roles = set(ENTRY)
found = set(re.findall(r"(?<![A-Za-z0-9])wf(?:-[a-z]+)?", region)) & roles
if found != {"wf", "wf-review"}:
    bad.append(f"AGENTS.md 진입점 확인 필요: {sorted(found)}")
for role in ("wf", "wf-review"):
    if f"[{role}](.agents/skills/{role}/SKILL.md)" not in region:
        bad.append(f"AGENTS.md → {role} 연결 누락")
for name in ENTRY:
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
# flowtest.py, 모델의 요구 발견은 goalflow가 확인한다. 여기서는 링크와 선택표만 검사한다.
# 파일이 있어도 역할을 잘못 연결하거나 인계를 지우거나, 정하지 않은 역할로 새 길을 내면 발견한다.
handoffs = {"wf": {"wf-define", "wf-design", "wf-improve", "wf-review"}, "wf-define": set(), "wf-design": set(), "wf-improve": {"wf-design"}, "wf-review": set()}
for owner in roles:
    linked = set(re.findall(r"\]\(\.\./([\w-]+)/SKILL\.md\)", texts.get(f"{owner}/SKILL.md", "")))
    if extra := linked - handoffs[owner]:
        bad.append(f"{owner} 가 정한 곳 밖의 역할을 직접 가리킨다: {sorted(extra)}")
for owner, destinations in handoffs.items():
    body = texts.get(f"{owner}/SKILL.md", "")
    for role in sorted(destinations):
        if f"[{role}](../{role}/SKILL.md)" not in body:
            bad.append(f"{owner} → {role} 인계 링크 확인 필요")

# 요청별 담당 역할과 끝나는 곳을 정한 표다. 뜻을 구절로 가려내지 않고 정한 표와 똑같은지만 본다.
# 표를 바꾸기로 정했으면 여기도 함께 바꾼다. 실제 답이 표를 따르는지는 예매 과제로 대조한다.
ROUTES = """\
| 맡긴 일 | 먼저 여는 역할 | 그 결과로 |
| --- | --- | --- |
| 현재 동작이나 필요성만 묻는다 | 메인이 확인한다 | 현재 동작과 근거만 답한다. |
| 만들거나 바꾼다 | [wf-define](../wf-define/SKILL.md) | 정해 주실 것이 있으면 묻고 끝낸다. 없으면 이어서 만든다. 요청한 변경을 설명만으로 끝내지 않는다. |
| 틀린 결과를 고친다 | [wf-improve](../wf-improve/SKILL.md)로 원인을 가른다 | wf-define으로 다음 조작의 결과까지 대조한다. 미결정이면 먼저 묻는다. 정해졌으면 고친다. |
| 원인이나 나아질 점을 찾는다 | wf-improve | 보고에서 끝낸다. |
| 방법이나 구조를 고른다 | [wf-design](../wf-design/SKILL.md) | 추천에서 끝낸다. |
| 만든 것을 검토한다 | [wf-review](../wf-review/SKILL.md) | 보고에서 끝낸다. |
| 요구만 정리한다 | wf-define | 정리에서 끝낸다. |"""
if "\n".join(l for l in texts.get("wf/SKILL.md", "").splitlines() if l.startswith("|")) != ROUTES:
    bad.append("wf/SKILL.md 의 선택표가 정한 표와 다르다")

# 메인이 사용자 대신 정리하는 판단 순서만 검사한다.
if re.findall(r"^\d\. \*\*(.+?)\*\*", texts.get("wf/SKILL.md", ""), re.M) != ["WHY", "WHAT", "DONE", "KEEP", "HOW"]:
    bad.append("wf/SKILL.md 판단 누락 또는 순서 변경")

# 한 역할로 들어와도 프로젝트에 설치된 동일한 비교 근거를 사용할 수 있어야 한다.
for role, reference in (("wf", "../../AGENTS.md"), ("wf", "wf/changes.md"), ("wf-design", "wf-improve/criteria.md"),
                        ("wf-review", "wf-improve/criteria.md"),
                        ("wf-improve", "wf-improve/criteria.md"), ("wf-define", "../../AGENTS.md"),
                        ("wf", "wf-improve/criteria.md"), ("wf-define", "wf-improve/criteria.md")):
    body = texts.get(f"{role}/SKILL.md", "")
    if role == "wf-review":
        # 검증 도구가 검토자에게 읽으라고 지정하는 절에서 연결돼야 한다.
        body = body.partition("## 검토자 기준\n")[2].split("\n## ", 1)[0]
    links = re.findall(r"\]\(([^)#]+)", body)
    if not any((SKILLS / role / link).resolve() == (SKILLS / reference).resolve() for link in links):
        bad.append(f"{role} 에서 {reference} 근거로 갈 수 없다")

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
print(f"단계 {len(ENTRY)}개·가리킴 검사, {len(bad)} failed")
sys.exit(1 if bad else 0)
