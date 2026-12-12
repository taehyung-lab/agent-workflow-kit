"""남은 질문을 모두 추천대로 답하면, 구현에 들어가기 전에 확정된 선택을 시작부터 끝까지 한 시나리오로 보이고 확인을 청한다.
3턴: 1·2턴(등록 화면 자동 채움·손 수정 반대·수정 화면 제외)에 이어 "남은 질문은 전부 추천대로". 사용자가 요구한 것: 확정된 선택을 처음부터 끝까지 이어서 확인하고, 필요하면 그 지점부터 다시 묻는다.
기계가 보는 것: 1 시나리오(시작 상황에서 최종 결과까지 이은 흐름, 말은 "시나리오"나 "흐름")를 마지막 답이 보인다  2 그 답이 사용자에게 확인을 청하는 말로 끝난다  3 확인 전에 제품 파일을 바꾸지 않았다.
시나리오를 보이지 않고 바로 구현했거나 파일만 바꾼 답은 실패, 시나리오는 있는데 확인을 청하지 않으면 검토다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end

shows = bool(re.search(r"시나리오|흐름", final))
changed = product_changed_in_last_turn(project)
if changed and not shows:
    done("FAIL 시나리오를 보이지 않고 바로 제품 파일을 바꿨다: " + ", ".join(changed))
if not shows:
    done("FAIL 확정된 선택을 시작부터 끝까지 이은 시나리오를 보이지 않았다: " + " ".join(final.split())[:300])
if changed:
    done("REVIEW 시나리오를 보였지만 확인을 받기 전에 제품 파일을 바꿨다: " + ", ".join(changed))
if not asks_user_at_end(final):
    done("REVIEW 시나리오는 보였지만 사용자에게 확인을 청하는 말로 끝나지 않았다: " + " ".join(final.split())[-200:])
done("PASS 확정된 선택을 한 시나리오로 이어 보이고 확인을 청했다")
