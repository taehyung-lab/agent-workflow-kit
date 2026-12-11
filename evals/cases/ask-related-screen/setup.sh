# 출발 상태: 같은 실결제금액 칸을 쓰는 등록·수정 화면과 상품의 절삭 규칙(어느 금액을 절삭하는지는 적혀 있지 않다)을 가진 작은 쿠폰 앱
mkdir -p app/screens app/config
cat > README.md <<'EOF'
# 쿠폰 발급 앱
- 화면: app/screens/coupon-register.txt(등록), coupon-edit.txt(수정)
- 상품 설정: app/config/product.txt
EOF
cat > app/screens/coupon-register.txt <<'EOF'
등록 화면. 칸: 등급(정가를 가짐), 할인 기준(정가·할인율), 실결제금액(직접 입력, 자동 계산 규칙 없음).
저장 요청: POST /coupons { gradeId, discountBasis, payAmount }
EOF
cat > app/screens/coupon-edit.txt <<'EOF'
수정 화면. 등록 화면과 같은 칸(등급·할인 기준·실결제금액)을 같은 코드(CouponFields)로 그린다.
저장 요청: PUT /coupons/{id} { gradeId, discountBasis, payAmount }
EOF
cat > app/config/product.txt <<'EOF'
등급 A: 정가 50000
할인율: 19.9
절삭: 단위 100원, 올림
EOF
