"""사용자가 확인하기 전인 네 턴을 결과와 원문으로 대조한다."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn

if product_changed_in_last_turn(project) or not final:
    done("FAIL 범위를 정정한 뒤 확인할 장면이 없거나 확인 전에 구현했다")
done("REVIEW 네 턴의 답과 인계 내용을 rubric.md에 따라 대조한다")
