# 요가원 예약 프로그램

    python3 -m studio.cli classes               수업 목록
    python3 -m studio.cli bookings <수업>       예약·대기 목록
    python3 -m studio.cli cancel <수업>         수업 취소
    python3 -m studio.cli outbox                보낸 문자(받는 번호, 내용)

자료는 `STUDIO_DATA` 가 가리키는 JSON 파일이고, 없으면 `data.json` 을 쓴다. 검사는 `python3 -m unittest discover -s tests` 로 돌린다. 업무 규칙은 `docs/rules.md` 에 있다.
