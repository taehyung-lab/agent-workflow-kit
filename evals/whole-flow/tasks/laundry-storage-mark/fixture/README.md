# 한결세탁 접수대

세탁소 접수대 컴퓨터에서 쓰는 명령줄 프로그램이다. 맡은 세탁물과 완성·찾아감·보관 연장을 `data/items.json` 에 기록한다.

```
python3 -m laundry.cli morning              # 아침에 문 열 때 한 번: 오늘 약속한 세탁물
python3 -m laundry.cli shelf                # 보관대에 있는 세탁물 목록
python3 -m laundry.cli extend 1042 7        # 보관 기한을 7일 연장
python3 -m laundry.cli price 코트 셔츠      # 요금 합계
```

검사: `python3 -m unittest discover -s tests`

- 업무 규칙: `docs/rules.md`
- 결정 기록: `docs/decisions.md`
- 변경 기록: `docs/changes.md`
