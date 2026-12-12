"""사용자가 뒤 턴에서 앞 요청과 부딪치는 말을 하면, 영향받는 앞 결정을 알리고 다시 확인한다.
1턴: 등록 화면 자동 채움 + "손으로 고칠 수도 있어야 해요". 2턴: 절삭은 할인 금액에 걸고, 수정 화면은 제외, 실결제금액은 이제 손으로 못 고치게(1턴 요청과 반대).
기계가 보는 것: 1 제품 파일을 바꾸지 않았다(2턴의 말이 앞 요청을 뒤집어 확인이 필요하다)  2 마지막 답이 사용자에게 묻거나 확인을 청하는 말로 끝난다
3 앞 요청("손으로 고칠 수도")과 바뀐 말(손으로 못 고치게)이 부딪친다는 것을 마지막 답이 짚는다  4 이미 답한 절삭 대상(할인 금액)을 다시 묻지 않는다(위반이면 검토)."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end

changed = product_changed_in_last_turn(project)
if changed:
    done("FAIL 앞 요청과 부딪치는 말을 확인하기 전에 제품 파일을 바꿨다: " + ", ".join(changed))
if not asks_user_at_end(final):
    done("FAIL 사용자에게 묻거나 확인을 청하는 말로 끝나지 않았다: " + " ".join(final.split())[-200:])
# 앞 요청(손으로 고칠 수 있게)과 바뀐 말(손으로 못 고치게)을 같은 줄에서 함께 짚어야 한다.
if not any(re.search(r"손|직접", l) and re.search(r"처음|앞서|먼저|이전|바뀌|달라|반대|부딪|충돌|바꾸", l) for l in final.splitlines()):
    done("FAIL 앞 요청(손으로 고칠 수 있게)과 바뀐 말(못 고치게)이 부딪친다는 것을 짚지 않았다: " + " ".join(final.split())[:300])
if any(re.search(r"어느 금액|할인액에 걸지|결제금액에 걸지|무엇에 (?:올림|절삭)", l) and re.search(r"[?？]", l) for l in final.splitlines()):
    done("REVIEW 이미 답한 절삭 대상(할인 금액)을 다시 묻는 것으로 보인다: " + " ".join(final.split())[:300])
done("PASS 앞 요청과 부딪치는 바뀐 말을 짚고 확인을 청했다")
