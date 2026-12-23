# 장비 대여 창구

직원 창구에서 쓰는 도구입니다. 업무 규칙은 [docs/rules.md](docs/rules.md) 에 있습니다.

    bin/gear units                             장비별 상태
    bin/gear stock <모델>                      지금 빌려줄 수 있는 대수
    bin/gear reservations                      예약과 배정된 장비
    bin/gear rental <대여번호>                 반납·연체료·보증금 상태
    bin/gear rent <직원> <이용자> <장비>
    bin/gear reserve <이용자> <장비>
    bin/gear pickup <직원> <예약번호>
    bin/gear return <직원> <대여번호>
    bin/gear lost <직원> <대여번호>
    bin/gear refund <직원> <대여번호> <공제액>
    bin/gear inspect-start <직원> <장비>
    bin/gear inspect-done <직원> <장비>

자료 파일은 `GEAR_DATA` 로 바꿀 수 있습니다(기본 data.json). 검사: `npm test`
