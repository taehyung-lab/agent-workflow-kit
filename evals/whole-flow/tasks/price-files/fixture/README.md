# 식자재 납품 전표

거래처별 단가로 납품 전표를 만든다. 사무실 두 사람이 쓴다.

- `data/prices/<거래처>.csv` 거래처별 단가 (품목, 단위, 단가)
- `data/invoices.json` 발행한 전표
- `supply/prices.py` 단가 읽기, `supply/invoice.py` 전표 발행
- `docs/단가관리.md` 단가를 정하고 바꾸는 규칙
- `docs/거래처.md` 거래처와 계약
- `docs/운영기록.md` 단가 변경과 처리한 일

검사: `python3 -m unittest discover -s tests`
