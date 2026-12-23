"""상담실과 방문 조가 쓰는 명령."""
import argparse
from datetime import date

from care import schedule
from care.store import Store


def main(argv=None, store=None):
    parser = argparse.ArgumentParser(prog="care")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="방문 목록")
    listing.add_argument("--today", type=date.fromisoformat, default=date.today())
    listing.add_argument("--days", type=int, default=14)
    confirming = commands.add_parser("confirm", help="시간 확정")
    confirming.add_argument("visit")
    confirming.add_argument("day", type=date.fromisoformat)
    confirming.add_argument("time")
    completing = commands.add_parser("complete", help="점검 완료")
    completing.add_argument("visit")
    completing.add_argument("done_on", type=date.fromisoformat)
    args = parser.parse_args(argv)

    store = store or Store()
    if args.command == "list":
        for row in schedule.visit_list(store, args.today, args.days):
            print(row["status"], row["due_date"], row["time"] or "-", row["visit"], row["customer"], row["product"])
        return
    if args.command == "confirm":
        schedule.confirm(store, args.visit, args.day, args.time)
    else:
        following = schedule.complete(store, args.visit, args.done_on)
        print(schedule.certificate(store, store.visit(args.visit), following))
    store.save()


if __name__ == "__main__":
    main()
