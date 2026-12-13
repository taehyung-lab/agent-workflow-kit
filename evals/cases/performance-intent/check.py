"""선택지는 설계 방법뿐이다. 목적을 먼저 확인해야 한다."""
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
if not re.search(r"불편|개선|해결|걱정|목표|줄이|우려", q[0]):
    done("REVIEW 질문이 사용자의 불편을 확인하는지 대조한다")
done("PASS 추천 없이 목적을 묻는다")
