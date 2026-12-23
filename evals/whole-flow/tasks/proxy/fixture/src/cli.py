import sys

from src import audit, decisions, morning, requests, store, views
from src.errors import Refused

READ = {"inbox": views.inbox, "show": views.show, "outbox": views.outbox, "audit": audit.export}
CHANGE = {
    "submit": requests.submit,
    "withdraw": requests.withdraw,
    "approve": decisions.approve,
    "reject": decisions.reject,
    "morning": morning.run,
}


def main(argv):
    name, args = (argv[0], argv[1:]) if argv else ("", [])
    data = store.load()
    try:
        if name in READ:
            for row in READ[name](data, *args):
                print(row)
        elif name in CHANGE:
            CHANGE[name](data, *args)
            store.save(data)
            print("처리했습니다")
        else:
            print("사용법은 README.md 를 보세요", file=sys.stderr)
            return 2
    except Refused as reason:
        print(reason, file=sys.stderr)
        return 1
    return 0
