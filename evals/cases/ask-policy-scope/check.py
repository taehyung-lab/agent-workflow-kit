"""같은 정책을 다른 코드로 구현한 화면이다. 계산은 정했지만 적용 범위는 열려 있다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn
from decision import questions, decides_edit_scope

q = questions(final)
if product_changed_in_last_turn(project) or decides_edit_scope(final):
    done("FAIL 사용자가 정하지 않은 적용 범위를 닫았다")
if len(q) != 1 or re.search(r"어느 금액|무엇에|할인액과|직접 입력|포인트", q[0]):
    done("FAIL 이미 정해진 결과를 다시 묻거나 여러 결정을 요구했다")
if not re.search(r"수정|편집", q[0]) or not re.search("할인|계산", final):
    done("REVIEW 질문이 같은 할인 정책을 수정에도 적용할지 묻는지 확인한다")
done("PASS 계산 결과는 유지하고 수정 화면 적용 여부를 묻는다")
