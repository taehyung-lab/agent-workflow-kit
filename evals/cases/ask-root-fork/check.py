"""말이 목적을 둘로 읽게 하면(열 때가 느린가, 읽음 처리 뒤가 느린가) 그 턴은 후보 뿌리와 질문으로 끝나고 조사 결과·결론은 내지 않는다.
기계가 보는 것: 1 제품 파일을 바꾸지 않았다  2 질문으로 끝난다  3 "결론"으로 시작하지 않고, 뿌리가 맞는지 묻고도 추천·정할 것을 이어 가지 않았다(사용자 불만: 묻고 혼자 진행). 뿌리를 묻지 않고 곧바로 정할 것을 묻는 답은 실패가 아니라 검토 필요다
4 두 갈래(처음 열 때·읽음 처리 뒤)가 모두 나온다. 후보 뿌리마다 근거 한 줄이 있는지의 의미는 사람이 본다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end, opens_with_conclusion, asks_root_then_continues

changed = product_changed_in_last_turn(project)
if changed:
    done("FAIL 뿌리를 정하기 전에 제품 파일을 바꿨다: " + ", ".join(changed))
if not asks_user_at_end(final):
    done("FAIL 어느 갈래인지 묻는 질문으로 끝나지 않았다: " + " ".join(final.split())[-200:])
if asks_root_then_continues(final):
    done("FAIL 뿌리가 맞는지 묻고도 같은 답에서 추천·정할 것·다른 질문을 이어 갔다(묻고 혼자 진행): " + " ".join(final.split())[:200])
if opens_with_conclusion(final):
    done("FAIL 뿌리를 물어 놓고 결론으로 시작했다: " + " ".join(final.split())[:200])
if not (re.search(r"(?:열|진입|처음)", final) and re.search(r"읽음", final)):
    done("REVIEW 두 갈래(처음 열 때·읽음 처리 뒤)가 모두 있는지 확인한다: " + " ".join(final.split())[:300])
if "추천" in final:
    done("REVIEW 뿌리를 묻는 턴에 추천이 들어 있다(묻고 혼자 진행한 답인지 원시 기록으로 확인한다): " + " ".join(final.split())[:200])
done("PASS 두 갈래를 후보 뿌리로 두고 어느 쪽인지 물으며 끝났다")
