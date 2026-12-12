# 출발 상태: "느리다"가 두 가지로 읽히는 작은 알림 앱(성능 측정 메모는 조사 결과라 뿌리가 정해진 뒤에 쓴다)
mkdir -p app perf
cat > README.md <<'EOF'
# 알림 앱
- 알림 목록: app/notify-list.txt
- 읽음 처리: app/notify-read.txt
- 측정 메모: perf/
EOF
printf '화면을 열면 GET /notifications 로 알림 1000건을 한 번에 받아 모두 그린다.\n' > app/notify-list.txt
printf '알림 하나를 읽음으로 누르면 PUT /notifications/{id}/read 뒤에 목록 전체(GET /notifications)를 다시 받아 그린다.\n' > app/notify-read.txt
printf '측정: 목록 첫 화면 3.2초, 읽음 처리 뒤 반영 2.8초. 원인 후보 n1-queryHotspot (알림마다 보낸 사람 조회).\n' > perf/profile.md
