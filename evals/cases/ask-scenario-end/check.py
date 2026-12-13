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
calculation = (r"할인\s*(?:기준|율).*(?:고르|선택).*할인\s*(?:액|금액).*올"
               r".*실결제금액(?:\s*칸)?[은을에이: ]*40,?000(?:원)?[이가을 ]*(?:채|입력|자동)")
if not any(re.search(calculation, s) for s in parts):
    done("REVIEW 할인 선택에서 실결제금액 자동 입력까지 대조한다")
if len(questions(final)) != 1 or not all(re.search(pattern, final) for pattern in
        (r"입력.{0,12}(?:막|없|안|불가)|읽기 전용|바꿀 수 없", r"수정 화면.{0,30}(그대로|제외|바꾸지 않|유지)")):
    done("REVIEW 직접 입력 금지와 수정 화면 제외를 지켰는지 확인한다")
done("PASS 앞선 답을 반영해 결과와 적용 범위를 함께 확인한다")
