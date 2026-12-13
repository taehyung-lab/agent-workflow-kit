# 수정은 별도 코드로 같은 할인 정책을 쓰고, 포인트는 입력 부품만 공유한다.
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
수정 화면. 등록과 같은 상품 할인 정책을 쓰며 별도 코드(EditCoupon)로 실결제금액을 입력한다.
저장 요청: PUT /coupons/{id} { gradeId, discountBasis, payAmount }
EOF
cat > app/config/product.txt <<'EOF'
등급 A: 정가 50000
할인율: 19.9
절삭: 단위 100원, 올림
EOF
cat > app/screens/points.txt <<'EOF'
회원 포인트는 쿠폰 등록과 같은 숫자 입력 부품을 쓴다. 할인 정책은 적용되지 않는다.
EOF
