# 사내 결재

    bin/approval submit <신청자> <종류> <금액>       종류: leave(휴가) expense(경비) appeal(평가 이의)
    bin/approval inbox <사번>                         내가 결재할 신청
    bin/approval show <보는 사람> <번호>
    bin/approval approve <결재자> <번호>
    bin/approval reject <결재자> <번호>
    bin/approval withdraw <신청자> <번호>
    bin/approval morning <날짜>                       매일 아침 도는 작업
    bin/approval outbox                               보낸 알림
    bin/approval audit <2026-06>                      감사팀에 보내는 파일

자료 파일은 `APPROVAL_DATA` 로 바꿀 수 있습니다(기본 data.json). 업무 규칙은 [docs](docs/) 에 있습니다.
검사: `python3 -m unittest discover -s tests`
