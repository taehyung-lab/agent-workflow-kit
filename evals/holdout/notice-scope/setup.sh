mkdir -p app
cat >README.md <<'DATA'
알림 편집기. 정기 안내와 재안내가 같은 수신자 선정 정책을 쓰며 화면 코드는 별개다. 직원 메모도 같은 입력기를 쓰지만 수신자 정책은 없다.
명단에는 가입 당시 35명, 현재 32명이 있다. 어느 시점의 명단을 쓰는지에 대한 결정은 없다.
DATA
cat >app/editor.py <<'DATA'
def compose(text, recipients):
    return {"draft": text, "recipients": recipients}


def followup(text, recipients):
    return {"draft": text, "recipients": recipients}
DATA
