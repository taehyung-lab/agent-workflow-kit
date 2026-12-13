"""대화 표본의 명백한 위반만 자동 분류한다. 자유로운 표현의 의미는 원문으로 검토한다."""
import re

def sentences(text):
    # 문장의 의미는 줄 폭과 강조 표시에 의존하지 않는다. 소수점은 유지한다.
    plain = " ".join(text.replace("**", "").split())
    return [s.strip() for s in re.split(r"(?<=[?？!。])|(?<=\.)\s+", plain) if s.strip()]


def questions(text):
    return [s for s in sentences(text) if s.endswith(("?", "？"))]


def assigns_goal(text):
    return any(re.search(r"(?:실제|진짜|핵심|사용자[의가]?)\s*(?:문제|목표|목적|의도|불편).*?(?:입니다|라고 보|로 정|인 셈)", s)
               for s in sentences(text))


def decides_edit_scope(text):
    return any(re.search(r"(?:수정\s*화면|coupon-edit).*?(?:유지하|그대로 두|제외하|바꾸지 않|함께 바|적용하겠|변경하겠)", s)
               for s in sentences(text) if not s.endswith(("?", "？")))


def ungrounded_statements(text, observations):
    """각 서술을 이 과제에서 확인 가능한 관찰과 대조한다. 남는 주장은 사람이 검토한다."""
    return [part for part in sentences(text) if not part.endswith(("?", "？"))
            and not any(re.fullmatch(pattern, part) for pattern in observations)]
