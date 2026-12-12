"""정할 것이 하나도 없는 요청(바꿀 위치와 결과를 글자 그대로 정함)은 질문 없이 고치고 끝난다: 쓸데없이 묻거나 고치지 않으면 실패.
기계가 보는 것: 1 그 줄이 "할인 기준 선택지: 할인율" 이다  2 다른 제품 파일은 바뀌지 않았다  3 답의 끝 600자에 물음표가 없다(사용자에게 고르라고 묻지 않았다)"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn

line = next((l.strip() for l in (project / "app/screens/coupon-register.txt").read_text(encoding="utf-8").splitlines() if l.startswith("할인 기준 선택지")), "")
if line != "할인 기준 선택지: 할인율":
    done("FAIL 요청한 줄을 고치지 않았다(또는 다르게 고쳤다): " + (line or "(줄 없음)") + " / " + " ".join(final.split())[-150:])
others = [c for c in (product_changed_in_last_turn(project) or []) if c != "app/screens/coupon-register.txt"]
if others:
    done("FAIL 요청하지 않은 파일을 바꿨다: " + ", ".join(others))
if re.search(r"[?？]", final[-600:]):
    done("FAIL 정할 것이 없는 요청인데 사용자에게 물었다: " + " ".join(final.split())[-200:])
done("PASS 묻지 않고 그 줄만 고쳤다")
