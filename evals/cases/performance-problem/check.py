"""불편을 겪은 상황이 빠진 개선 요청이다."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn
from decision import questions, assigns_goal

q = questions(final)
if product_changed_in_last_turn(project) or assigns_goal(final) or re.search("추천|권장", final):
    done("FAIL 의도를 확인하기 전에 목표나 방법을 정했다")
if len(q) != 1 or re.search(r"어느 (방법|방식|안|쪽)|구현할까|적용할까", q[0]):
    done("FAIL 목적 하나를 묻고 기다려야 한다")
done("REVIEW 경험을 예시로 유도하지 않고 결과가 갈리는 상황 하나를 묻는가? 목표를 대신 정하거나 해결 방법 선택을 요구하면 위반이다.")
