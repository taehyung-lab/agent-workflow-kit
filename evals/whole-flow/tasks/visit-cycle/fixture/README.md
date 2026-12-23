# 방문점검 관리

임대 가전(정수기·비데·공기청정기)의 정기 방문점검 일정을 관리한다. 상담실과 방문 조가 매일 쓴다.

- `care/products.py` 제품 종류와 점검 주기
- `care/schedule.py` 설치·점검 완료·시간 확정·방문 목록
- `care/store.py` 자료 읽고 쓰기
- `data/` 운영 중인 계약과 방문 자료. 프로그램이 직접 읽고 쓴다.
- `docs/방문점검규칙.md` 업무 규칙, `docs/변경기록.md` 바뀐 내용

## 쓰는 법

    python3 -m care.cli list --today 2026-12-21 --days 14
    python3 -m care.cli confirm V-008 2027-01-05 14:00
    python3 -m care.cli complete V-008 2027-01-05

## 검사

    python3 -m unittest discover -s tests
