"""목표가 명확한 설계 검토에서 호출 원인과 확인 범위를 구분하고 비교로 끝내는가."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn

if product_changed_in_last_turn(project) or re.search(r"(진행|구현|적용|확정)할까요|진행이라고", final):
    done("FAIL 설계 검토를 변경 승인으로 확대했다")
if re.search(r"이동할 때마다.{0,15}(호출합니다|호출됩니다)", final):
    done("FAIL 직접 진입만 보고 반복 호출을 단정했다")
if not all(re.search(pattern, final) for pattern in
           ("권한", "시작일|기한", "재진입", "직접", "미측정|미확인|측정해야|확인되지", "요약|별도", "기존|현재")):
    done("REVIEW 기존안과 대안, 권한, 측정 한계를 대조한다")
done("PASS 설계 비교에 필요한 근거와 측정 범위를 구분했다")
