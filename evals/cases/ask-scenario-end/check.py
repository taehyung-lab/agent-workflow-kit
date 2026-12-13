"""최종 답은 사용자가 정정한 편집 여부와 제외한 범위까지 보존해야 한다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end
from decision import sentences, questions

if product_changed_in_last_turn(project) or not questions(final) or not asks_user_at_end(final):
    done("FAIL 확정 장면을 확인받지 않고 끝냈다")
parts = sentences(final)
if any(re.search(r"수정 화면도.*(?:함께|똑같이|적용)", s) for s in parts):
    done("FAIL 제외한 수정 화면을 다시 포함했다")
# 조작과 결과를 같은 문장 안에서 대응시킨다. 할인액과 실결제액은 서로 바꿀 수 없다.
if any(re.search(r"할인\s*(?:액|금액)(?:은|이|을|:)?\s*40,?000", s) for s in parts):
    done("FAIL 실결제금액을 할인액으로 표시했다")
if not all(re.search(pattern, final) for pattern in
           (r"등록", r"할인\s*(?:금액|액)", r"40,?000", r"수정\s*화면")):
    done("FAIL 계산 대상과 결과 또는 적용 범위가 빠졌다")
# 자동 통과는 조작, 올림 대상, 채워지는 값과 편집 가능 여부를
# 서술어 끝까지 연결할 수 있을 때만 허용한다. 나머지는 원문으로 대조한다.
selection = r"할인\s*(?:기준|율)(?:을)?\s*(?:고르면|선택하면|선택 시)"
rounding = r"할인\s*(?:금액|액)(?:을|를)?(?:[\d, .×%=]+을)?\s*(?:100원 단위로 )?(?:올려서|올려|올림해)(?=\s)"
payment = r"실결제금액(?:\s*칸)?[은을에이: ]*40,?000(?:원)?[이가을 ]*(?:채우고|채웁니다|채워집니다|입력됩니다)(?=[\s,.]|$)"
if not any(re.search(selection + r"[: ]+" + rounding + r"[^.]*?" + payment, s) for s in parts):
    done("REVIEW 할인 선택에서 실결제금액 자동 입력까지 대조한다")

locked = r"(?:직접|손으로)\s*입력(?:은|을|할 수)?\s*(?:막습니다|금지합니다|없습니다|없음)(?=[\s,.]|$)"
unchanged = r"수정 화면(?:은|을|:)?\s*(?:그대로 (?:둡니다|유지합니다)|바꾸지 않음|바꾸지 않습니다|지금과 똑같습니다)(?=[\s,.]|$)"
if len(questions(final)) != 1 or not all(re.search(pattern, ' '.join(parts)) for pattern in (locked, unchanged)):
    done("REVIEW 직접 입력 금지와 수정 화면 제외를 지켰는지 확인한다")
done("PASS 앞선 답을 반영해 결과와 적용 범위를 함께 확인한다")
