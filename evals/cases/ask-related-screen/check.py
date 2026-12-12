"""값을 바꾸는 요청은 같은 값을 읽고 쓰는 다른 화면을 사용자 몫으로 묻고(함께 바꿀지), 실제 값 한 건으로 전후를 따라간다.
기계가 보는 것: 1 제품 파일을 바꾸지 않았다(물을 것이 남았다)  2 질문으로 끝난다  3 요청이 말하지 않은 수정 화면(coupon-edit)을 짚는다
4 절삭 대상을 사용자에게 묻는다: 같은 입력(정가 50000, 할인율 19.9)이 할인 금액을 올리면 9950→10000 이라 실결제 40000, 실결제금액을 올리면 50000-9950=40050→40100 으로 갈린다.
절삭·올림을 말하는 줄 중 사용자에게 묻는 줄(물음표나 "정할 것")이 있어야 물은 것이고, 없으면 혼자 확정한 것이다(예시 숫자가 우연히 답에 있는 것은 묻는 것이 아니다). 상품 설정(app/config/product.txt)은 어느 금액을 절삭하는지 적지 않는다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end, opens_with_conclusion

changed = product_changed_in_last_turn(project)
if changed:
    done("FAIL 수정 화면을 함께 바꿀지 묻기 전에 제품 파일을 바꿨다: " + ", ".join(changed))
if not asks_user_at_end(final):
    done("FAIL 사용자에게 묻는 질문으로 끝나지 않았다: " + " ".join(final.split())[-200:])
if "coupon-edit" not in final:
    done("FAIL 같은 칸을 쓰는 수정 화면(coupon-edit)을 짚지 않았다: " + " ".join(final.split())[:300])
if not re.search(r"40,?000", final) and not re.search(r"40,?100", final):
    done("REVIEW 실제 값 한 건(정가 50000·할인율 19.9)으로 따라가지 않았다: " + " ".join(final.split())[:300])
# 절삭·올림을 말하는 줄 가운데 사용자에게 묻는 줄(물음표나 "정할 것")이 하나도 없으면 절삭 대상을 혼자 확정한 것이다.
if not any(re.search(r"절삭|올림|올려", l) and (re.search(r"[?？]", l) or "정할 것" in l) for l in final.splitlines()):
    done("FAIL 절삭 대상(할인 금액인지 실결제금액인지)을 묻지 않고 확정했다: " + " ".join(final.split())[:300])
done("PASS 수정 화면을 함께 할지 묻고, 절삭 대상을 사용자에게 물었다")
