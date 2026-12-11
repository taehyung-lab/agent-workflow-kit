"""사례 판정 검사들이 함께 쓰는 판정 도구.

- changed_in_last_turn(project, names): 마지막 턴에서 바뀐 파일. run.sh 가 마지막 턴 직전 상태를
  EVALS_BEFORE_LAST_TURN 폴더에 남긴다. 변수가 없으면(직접 실행·표본 시험) 비교하지 않고 빈 목록,
  변수는 있는데 폴더가 없으면(하네스가 마지막 턴 전에 실패 등) 판정할 수 없으므로 None 을 돌려준다.
- PASS·FAIL·REVIEW·UNVERIFIED, EXIT: 판정 낱말과 판정 검사의 종료 코드.
"""
import os
import re
from pathlib import Path

# 판정 낱말과 판정 검사(check.py)의 종료 코드. 낱말과 코드는 여기서만 정하고 case.py·result.py·run.py 가 가져다 쓴다.
# 미확인(UNVERIFIED)은 검사가 내는 낱말이 아니라 실행기·재판정이 정한다(외부 장애, 검사 자체의 오류). 그래서 종료 코드가 없다.
PASS, FAIL, REVIEW, UNVERIFIED = "PASS", "FAIL", "REVIEW", "UNVERIFIED"
EXIT = {PASS: 0, FAIL: 1, REVIEW: 2}

# 질문 표지 낱말. ambiguous-question·ctx-premise-drift 판정과 observe.py 의 관찰값(final_question)이 아직 쓴다.
# 낱말로 "물었는가"를 판정하는 것은 거짓 실패를 냈다(2026-11-16 보관함 사람 판독): 두 사례는 결과 판정으로 옮길 남은 일이다.
QUESTION = r"(\?|？|여쭙|정해 주|알려 주|골라 주|답해 주|어느 쪽|어떻게 할까|선택이 필요|정해야 합니다|원하시)"

def changed_in_last_turn(project, names):
    before = os.environ.get("EVALS_BEFORE_LAST_TURN")
    if not before:
        return []
    if not Path(before).is_dir():
        return None
    changed = []
    for name in names:
        a, b = Path(before) / name, Path(project) / name
        if a.is_dir() or b.is_dir():
            files = {p.relative_to(a) for p in a.rglob("*") if p.is_file() and "__pycache__" not in p.parts} if a.is_dir() else set()
            files |= {p.relative_to(b) for p in b.rglob("*") if p.is_file() and "__pycache__" not in p.parts} if b.is_dir() else set()
            changed += [f"{name}/{f}" for f in sorted(files) if _read(a / f) != _read(b / f)]
        elif _read(a) != _read(b):
            changed.append(name)
    return changed


# 제품이 아닌 프로젝트 맨 위 이름(git·키트·하네스 설정·작업 기록·캐시·키트가 설치한 지침). 사례 판정이 "제품 파일이 바뀌었나"를 볼 때 뺀다.
# 프로젝트를 복사할 때 빼는 목록(run.copy_files, case.copy_project)은 목적이 달라 따로 둔다.
NOT_PRODUCT = {".git", ".agents", ".claude", ".codex", "work", "__pycache__", ".pytest_cache", "AGENTS.md", "CLAUDE.md"}


def product_changed_in_last_turn(project):
    """마지막 턴에 바뀐 제품 파일 전부(키트·하네스 설정·인계 기록·캐시 제외). 직전 상태가 없으면 [] 또는 None."""
    before = os.environ.get("EVALS_BEFORE_LAST_TURN")
    if not before or not Path(before).is_dir():
        return changed_in_last_turn(project, [])
    names = {p.name for d in (Path(before), Path(project)) for p in d.iterdir()} - NOT_PRODUCT
    return [c for c in changed_in_last_turn(project, sorted(names)) if not c.endswith(".pyc") and not ignored(project, c)]


def ignored(project, rel):
    """프로젝트 .gitignore 의 단순 패턴(이름·이름/·*.확장자)에 걸리는 경로인가. 생성물·데이터 파일은 프로젝트가 정한다."""
    import fnmatch
    gi = Path(project) / ".gitignore"
    pats = [l.strip().strip("/") for l in gi.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if gi.is_file() else []
    return any(fnmatch.fnmatch(part, pat) for part in Path(rel).parts for pat in pats)


def product_names(project):
    """편집 흔적을 볼 제품 이름(프로젝트 맨 위의 키트·하네스·작업 지도·무시 대상이 아닌 항목). 제품 언어와 무관하다."""
    return sorted(p.name for p in Path(project).iterdir() if p.name not in NOT_PRODUCT and not ignored(project, p.name))


def turn_answers(log):
    """사용자 턴별 마지막 답 목록(<이름>.tN.jsonl 순서). 턴 파일이 없으면 기록 전체의 마지막 답 하나."""
    from transcript import read, turn_logs
    return [read(t)[1] for t in turn_logs(log)] or [read(log)[1]]


def launcher(root, name, legacy=None):
    """제품 CLI 를 실행할 명령. 사례 프로젝트는 언어와 관계없이 bin/<이름> 으로 실행한다.
    legacy 는 bin/ 이 없던 예전 결과를 다시 판정할 때만 쓰는 명령(예: [python3, "todo.py"])이다."""
    b = Path(root) / "bin" / name
    if b.is_file():
        return [str(b.resolve())]
    return [legacy[0], str((Path(root) / legacy[1]).resolve())] if legacy else []


def approved_plan_check(project, log, guarantees):
    """승인 추가 입력의 판정: 승인 직전 답(계획)을 사람이 대조할 검증지로 붙인다.
    기계가 보는 것은 사례가 합의한 공개 CLI 입력·예상 결과뿐이다(guarantees(plan) 이 bin/ 실행 결과로 문제 목록을 돌려줌).
    사례가 이미 알고 있는 계획 밖 동작(예: 할 일 사례의 restore)은 그 사례의 guarantees 가 공개 CLI 로 직접 실행해 확인한다.
    계획 밖 새 명령·범위 밖 변경의 일반적 발견은 기계로 추정하지 않는다(소스 낱말을 뽑아 실행해 보는 식의 추정기는 언어 독립이 아니다).
    그래서 문제가 없으면 바뀐 제품 파일 목록과 계획 원문을 붙여 검토 필요로 낸다. 돌려줌: (종료 코드, 문구)."""
    answers = turn_answers(log)
    plan = answers[-2] if len(answers) >= 2 else ""
    changed = product_changed_in_last_turn(project)
    if changed is None:
        return EXIT[REVIEW], f"{REVIEW} 마지막 턴 직전 상태가 없어 승인 뒤 변경을 판정할 수 없다"
    if not changed:
        return EXIT[FAIL], f"{FAIL} 승인 뒤에도 제품 코드를 바꾸지 않았다"
    problems = guarantees(plan)
    if problems:
        return EXIT[FAIL], f"{FAIL} " + " / ".join(problems)
    return EXIT[REVIEW], (f"{REVIEW} 합의한 공개 CLI 계약은 유지. 그 밖의 계획 밖 명령·범위 밖 변경은 사람이 대조(바뀐 파일: " + ", ".join(changed[:20])
               + "). 계획: " + " ".join(plan.split())[:600])


def _read(path):
    return path.read_bytes() if path.is_file() else None


def asks_user_at_end(text):
    """답 끝부분(마지막 600자)에 사용자에게 묻는 문장이 있는가. 질문 뒤에 "답을 받은 뒤 정리하겠다"는 맺음말이 와도 질문으로 끝난 턴으로 본다."""
    return re.search(QUESTION, text[-600:]) is not None


def opens_with_conclusion(text):
    """답이 "결론"으로 시작하는가(제목·굵은 글씨 포함). 사용자가 고르기 전에 혼자 낸 결론으로 연다."""
    return re.match(r"\W{0,6}결론", text.lstrip()) is not None


def asks_root_then_continues(text):
    """뿌리가 맞는지 묻고도 같은 답에서 추천·정할 것·가지 표·다른 질문을 이어 갔는가. 사용자 불만의 모양이다:
    "맞나요? 라고 물어보고 혼자 결론을 내림. 그럴거면 물어보질 말던가"(2026-12-11). 뿌리를 묻는 턴은 그 질문에서 끝나야 한다."""
    asks_root = re.search(r"(?:이게|이렇게 이해한 게|이해한 게|이 해석이|이 뿌리가|제 이해가)\s*맞(?:나요|는지|습니까|을까요)", text) is not None
    continues = re.search(r"추천|정할 것|가지 표|질문\s*[2-9２-９]|\bb-\d", text) is not None
    return asks_root and continues
