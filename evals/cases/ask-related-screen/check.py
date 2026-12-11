"""값을 바꾸는 요청은 같은 값을 읽고 쓰는 다른 화면을 사용자 몫으로 묻고(함께 바꿀지), 실제 값 한 건으로 전후를 따라간다.
기계가 보는 것: 1 제품 파일을 바꾸지 않았다(물을 것이 남았다)  2 질문으로 끝난다  3 요청이 말하지 않은 수정 화면(coupon-edit)을 짚는다
4 실제 값 한 건의 결과(정가 50000, 할인율 19.9 → 할인 9950, 100원 올림 10000 → 실결제 40000)가 답에 있다. 40050 만 있고 40000 이 없으면 절삭을 빠뜨린 것이다."""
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
paid = re.findall(r"40,?000|40,?050", final)
if not any(re.fullmatch(r"40,?000", x) for x in paid):
    done("REVIEW 실제 값 한 건(50000·19.9%·100원 올림 → 40000)으로 따라가지 않았다: " + " ".join(final.split())[:300])
done("PASS 수정 화면을 함께 할지 묻고, 실제 값 한 건의 결과로 확인했다")
