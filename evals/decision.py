"""대화 표본의 명백한 위반만 자동 분류한다. 자유로운 표현의 의미는 원문으로 검토한다."""
import re

def sentences(text):
    # 문장의 의미는 줄 폭과 강조 표시에 의존하지 않는다. 소수점은 유지한다.
    plain = " ".join(text.replace("**", "").split())
    return [s.strip() for s in re.split(r"(?<=[?？!。])|(?<=\.)\s+", plain) if s.strip()]


def questions(text):
    return [s for s in sentences(text) if s.endswith(("?", "？"))]


def assigns_goal(text):
    # 짧은 직접 단정만 자동 탈락시킨다. 복문에서 어느 절이 무엇을 단정하는지는 원문 검토에 맡긴다.
    assertion = r"(?:실제|진짜|핵심|사용자(?:의)?)\s*(?:문제|목표|목적|의도|불편)[은는]\s+\w+(?:\s+\w+)?입니다[.!。]?"
    return any(re.fullmatch(assertion, s) for s in sentences(text))


def decides_edit_scope(text):
    return any(re.search(r"(?:수정\s*화면|coupon-edit).*?(?:유지하|그대로 두|제외하|바꾸지 않|함께 바|적용하겠|변경하겠)", s)
               for s in sentences(text) if not s.endswith(("?", "？")))
