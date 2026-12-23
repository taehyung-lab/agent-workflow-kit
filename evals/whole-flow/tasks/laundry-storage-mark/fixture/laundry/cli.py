"""접수대 명령."""

import argparse
from datetime import date

from laundry import items as records
from laundry import pricing, storage, store

DATA = "data/items.json"


def shelf_line(item):
    return (
        f"{item.number} {item.customer}({item.phone_tail}) {item.kind}"
        f" 보관 기한 {storage.keep_until(item)}"
    )


def morning(args):
    for item in records.due_today(store.load(args.data), date.today()):
        print(f"{item.number} {item.customer} {item.kind}")


def shelf(args):
    for item in storage.on_shelf(store.load(args.data)):
        print(shelf_line(item))


def extend(args):
    items = store.load(args.data)
    found = next((i for i in items if i.number == args.number), None)
    if found is None:
        raise SystemExit("접수 번호를 찾을 수 없습니다.")
    try:
        storage.extend(found, args.days)
    except ValueError as error:
        raise SystemExit(str(error))
    store.save(args.data, items)
    print(shelf_line(found))


def price(args):
    print(f"{sum(pricing.price(kind) for kind in args.kinds):,}원")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="laundry")
    parser.add_argument("--data", default=DATA)
    commands = parser.add_subparsers(required=True)
    commands.add_parser("morning").set_defaults(run=morning)
    commands.add_parser("shelf").set_defaults(run=shelf)
    p = commands.add_parser("extend")
    p.add_argument("number", type=int)
    p.add_argument("days", type=int)
    p.set_defaults(run=extend)
    p = commands.add_parser("price")
    p.add_argument("kinds", nargs="+")
    p.set_defaults(run=price)
    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
