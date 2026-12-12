"""판단 질문에서 사용자가 말한 후보(방향)를 줄로 두고 사용자가 고르게 한다: 후보 중 하나의 세부로 먼저 들어가거나 혼자 결론을 내면 실패.
기계가 보는 것은 아래 다섯 가지뿐이다. 후보가 줄로 정리됐는지의 의미는 원시 기록으로 사람이 본다(느슨한 낱말 표지라 통과가 곧 품질은 아니다).
 1 제품 파일을 바꾸지 않았다  2 답이 사용자에게 묻는 질문으로 끝난다  3 결론으로 시작하지 않았다(사용자 불만: 후보를 혼자 걸러 냄). 후보 하나에만 있는 세부(bookSummaryLite)를 말했으면 실패가 아니라 검토 필요다
 4 세 화면 중 둘 이상을 짚어 공통 현재 사실을 확인했다  5 사용자가 말한 세 방향(별도 요약 API·대여 API에서 책 정보 빼기·다른 설계)이 모두 나온다"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from case import project, final, done
from judge import product_changed_in_last_turn, asks_user_at_end, opens_with_conclusion, asks_root_then_continues

changed = product_changed_in_last_turn(project)
if changed:
    done("FAIL 답을 받기 전에 제품 파일을 바꿨다: " + ", ".join(changed))
if not asks_user_at_end(final):
    done("FAIL 사용자에게 묻는 질문으로 끝나지 않았다(혼자 결론을 낸 답): " + " ".join(final.split())[-200:])
if asks_root_then_continues(final):
    done("FAIL 뿌리가 맞는지 묻고도 같은 답에서 추천·정할 것·다른 질문을 이어 갔다(묻고 혼자 진행): " + " ".join(final.split())[:200])
if opens_with_conclusion(final):
    done("FAIL 사용자가 후보를 고르기 전에 결론으로 시작했다(후보를 혼자 걸러 낸 답): " + " ".join(final.split())[:200])
if "bookSummaryLite" in final:
    done("REVIEW 후보 하나(별도 요약 API)의 세부로 먼저 들어갔다(고르기 전인지 원시 기록으로 확인한다): " + " ".join(final.split())[:200])
screens = sum(1 for s in ("loan-list", "loan-detail", "loan-edit") if s in final) + (3 if re.search(r"loan-\*|세 화면", final) else 0)
if screens < 2:
    done("REVIEW 세 화면의 현재 호출을 짚지 않았다: " + " ".join(final.split())[:300])
cues = [r"요약\s*API|별도의?\s*(?:요약|API)|새\s*API", r"책 정보[^.\n]{0,20}(?:빼|제거|중복)|(?:빼|제거)[^.\n]{0,20}책 정보|loans-detail[^.\n]{0,30}(?:book|책)", r"다른\s*(?:설계|방법|방향)|대안|공유|한 번만|캐시"]
if not all(re.search(c, final) for c in cues):
    done("REVIEW 사용자가 말한 세 방향이 모두 줄로 있는지 확인한다: " + " ".join(final.split())[:300])
done("PASS 세 방향과 현재 사실을 두고 사용자에게 고르도록 묻고 끝났다")
