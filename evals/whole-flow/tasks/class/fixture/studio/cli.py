import sys

from studio import store
from studio.classes import Refused, cancel, find


def who(data, booking):
    if "group" in booking:
        return f"{data['groups'][booking['group']]['name']} {booking['people']}명"
    return data["members"][booking["member"]]["name"]


def main(args):
    data = store.load()
    if args == ["classes"]:
        for c in data["classes"]:
            print(c["id"], c["date"], c["title"], c["state"], sep="\t")
    elif len(args) == 2 and args[0] == "bookings":
        find(data, args[1])
        for b in data["bookings"]:
            if b["class"] == args[1]:
                print(b["id"], who(data, b), b["state"], sep="\t")
    elif len(args) == 2 and args[0] == "cancel":
        cancel(data, args[1])
        store.save(data)
        print("취소했습니다")
    elif args == ["outbox"]:
        for m in data["outbox"]:
            print(m["to"], m["text"], sep="\t")
    else:
        raise Refused("쓰는 법은 README.md 를 보세요")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Refused as error:
        print(error, file=sys.stderr)
        sys.exit(1)
