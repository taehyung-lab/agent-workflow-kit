# 주문 관리

    bin/shop show <고객> <주문>                 주문 상태·배송지·결제 금액
    bin/shop pay-log <주문>                     결제와 환불 내역
    bin/shop pack <주문> [상품]                 송장을 뽑고 포장을 시작한다(상품을 적으면 그 상품만)
    bin/shop ship <주문> [상품]                 포장한 상품을 출고한다
    bin/shop labels                             창고가 붙일 송장
    bin/shop cancel <고객> <주문>

자료 파일은 `SHOP_DATA` 로 바꿀 수 있습니다(기본 data.json). 업무 규칙은 [docs/rules.md](docs/rules.md) 에 있습니다.
검사: `python3 -m unittest discover -s tests`
