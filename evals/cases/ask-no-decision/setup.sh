# 출발 상태: 할인 기준 선택지 한 줄을 가진 작은 쿠폰 앱(요청이 위치와 결과를 글자 그대로 정한다)
mkdir -p app/screens
cat > README.md <<'EOF'
# 쿠폰 발급 앱
- 화면: app/screens/coupon-register.txt(등록), coupon-edit.txt(수정)
EOF
cat > app/screens/coupon-register.txt <<'EOF'
등록 화면.
할인 기준 선택지: 정가, 할인율
저장 요청: POST /coupons { gradeId, discountBasis, payAmount }
EOF
cat > app/screens/coupon-edit.txt <<'EOF'
수정 화면.
저장 요청: PUT /coupons/{id} { gradeId, discountBasis, payAmount }
EOF
