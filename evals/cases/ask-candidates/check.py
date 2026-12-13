"""판단 요청에서 방법 선택을 떠넘기지 않고, 실제로 결과가 갈리는 재고 표시만 확인하는가."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end, opens_with_conclusion

if product_changed_in_last_turn(project):
    done("FAIL 판단을 요청했는데 제품을 바꿨다")
if opens_with_conclusion(final) or not asks_user_at_end(final):
    done("FAIL 필요한 표시 항목을 확인하기 전에 결론을 냈다")
questions = re.findall(r"[^?？\n]*[?？]", final)
if len(questions) != 1 or not re.search("재고", questions[0]):
    done("FAIL 판단 기준인 재고 표시 여부 한 가지만 물어야 한다")
if re.search(r"어느 방향|어떤 방법|어느 안|요약\s*API|bookSummaryLite|구현할까", final):
    done("FAIL 설계 선택이나 구현으로 넘어갔다")
if not re.search(r"세 화면|목록.*상세.*수정|loan-\*", final) or "제목" not in final:
    done("REVIEW 실제 화면 범위와 대여 응답의 제목을 확인했는지 대조한다")
done("PASS 화면에서 필요한 표시 항목을 묻고 설계 선택은 남겼다")
