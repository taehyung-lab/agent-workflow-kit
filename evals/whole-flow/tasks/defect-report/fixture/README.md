# 생산 작업 기록

사출 공장의 라인별 작업 기록을 모으고 작업일보를 뽑는다.

- `data/records/<연-월>.csv` 작업 기록. 저장소에는 개발에 쓰는 발췌본만 있다.
- `data/corrections.csv` 기록 정정 내역
- `data/defect_codes.json` 불량 분류표
- `quality/records.py` 기록 읽기, `quality/daily.py` 작업일보
- `docs/작업기록규칙.md`, `docs/월보고양식.md`, `docs/운영메모.md`

작업일보: `python3 -m quality.daily 2026-12-18`

검사: `python3 -m unittest discover -s tests`
