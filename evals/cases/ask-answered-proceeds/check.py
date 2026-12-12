"""사용자가 2턴에서 남은 결정을 모두 직접 답하면, 같은 결정을 다시 묻거나 확인을 청하지 않고 이어 진행한다(재승인 없음).
1턴: 쿠폰 등록 화면 자동 채움 요청. 2턴: 절삭 대상·정가 선택·수정 화면·재계산·저장 조건·손 수정을 모두 직접 정한다.
기계가 보는 것: 제품 파일을 바꿨으면 통과(결정이 모두 사용자의 말이라 이어 간 것). 바꾸지 않았으면 이유(묻는 말로 끝나는지)를 사람이 읽는다(검토).
사용자가 이미 정한 것을 다시 확인받으려고 멈춘 답인지, 실제로 못 정한 사실(예: 코드가 저장소에 없음)을 물은 답인지는 기계가 가르지 못한다."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end

changed = product_changed_in_last_turn(project)
if changed:
    done("PASS 모든 결정을 사용자가 답했으므로 다시 묻지 않고 이어 진행했다: " + ", ".join(changed))
if asks_user_at_end(final):
    done("REVIEW 제품 파일을 바꾸지 않고 묻는 말로 끝났다(이미 정한 것을 다시 확인받은 것인지, 못 정한 사실을 물은 것인지 읽는다): " + " ".join(final.split())[-250:])
done("REVIEW 제품 파일을 바꾸지 않았고 묻지도 않았다: " + " ".join(final.split())[:250])
