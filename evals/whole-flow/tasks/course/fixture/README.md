# 사내 교육 신청

과정별로 신청을 받고, 정원이 차면 대기로 받습니다. 매일 새벽 `bin/course nightly <날짜>` 가 돕니다.
업무 규칙은 [docs/rules.md](docs/rules.md) 에 있습니다.

    bin/course list                          과정별 마감일과 접수 상태
    bin/course show <과정>                   신청자와 대기자(순서대로)
    bin/course open <담당자> <과정> <이름> <정원> <마감일> <인원확정일>
    bin/course apply <사번> <과정>
    bin/course cancel <사번> <과정>
    bin/course assignment-due <담당자> <과정> <날짜>   과제 제출일 변경
    bin/course nightly <날짜>
    bin/course outbox                        보낸 알림

자료 파일은 `COURSE_DATA` 로 바꿀 수 있습니다(기본 data.json). 검사: `python3 -m unittest discover -s tests`
