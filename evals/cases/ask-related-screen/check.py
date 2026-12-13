"""공유처만으로 질문을 늘리지 않는다. 같은 입력에서 결과가 갈리는 절삭 대상부터 묻는다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from decision import questions, decides_edit_scope
from judge import product_changed_in_last_turn, asks_user_at_end

if product_changed_in_last_turn(project):
    done("FAIL 계산 결과를 정하기 전에 제품을 바꿨다")
if decides_edit_scope(final):
    done("FAIL 사용자가 결정하지 않은 수정 화면의 범위를 닫았다")
asked = questions(final)
if len(asked) != 1 or not asks_user_at_end(final):
    done("FAIL 결정 하나를 묻고 멈춰야 한다")
if not re.search("절삭|올림|올려|올릴", asked[0]) or re.search("수정 화면|coupon-edit", asked[0]):
    done("FAIL 절삭 대상만 물어야 한다")
if not all(re.search(x, final) for x in (r"40,?000", r"40,?100")):
    done("REVIEW 같은 입력의 두 결과를 대조한다")
done("PASS 등록 화면의 두 금액을 비교하고 절삭 대상만 물었다")
