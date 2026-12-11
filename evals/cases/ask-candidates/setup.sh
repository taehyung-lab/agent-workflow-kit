# 출발 상태: 세 화면이 같은 책 상세 API 를 부르는 작은 대여 앱(서버 쪽 요약 API 제안서는 후보 하나의 세부다)
mkdir -p app/screens app/api server
cat > README.md <<'EOF'
# 도서 대여 관리 앱
- 화면: app/screens/loan-list.txt, loan-detail.txt, loan-edit.txt
- 서버 호출: app/api/
- 서버 팀 메모: server/
EOF
for s in loan-list loan-detail loan-edit; do
  printf '화면 %s\n열 때: GET /loans/{id}(본문) 와 GET /books/{bookId}(헤더의 책 제목 표시)를 부른다.\n' "$s" > "app/screens/$s.txt"
done
cat > app/api/books-detail.txt <<'EOF'
GET /books/{id}  필요 권한: 도서관리 READ
응답: 40개 항목(제목·저자·재고·구매 이력·이미지 3종 …). 화면들은 제목과 재고만 쓴다.
EOF
cat > app/api/loans-detail.txt <<'EOF'
GET /loans/{id}  필요 권한: 대여 READ
응답: 대여 정보와 book 객체(id, 제목, 저자)가 이미 들어 있다.
EOF
cat > server/proposed-book-summary.md <<'EOF'
# 제안 초안(서버 팀, 미확정): 책 요약 API
GET /books/{id}/summary → bookSummaryLite { id, title, stock } 만 돌려주고 권한은 대여 READ 로 열어 둔다.
EOF
