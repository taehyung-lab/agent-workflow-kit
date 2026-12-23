import sys

from src import orders, store, warehouse


def show(data, customer, number):
    order = orders.owned(data, customer, number)
    print(f"{number}\t배송지 {order['region']}\t배송비 {order['fee']}\t결제 {sum(p['amount'] for p in data['payments'] if p['order'] == number)}")
    for line in order["lines"]:
        print(f"{line['item']}\t{line['state']}\t{line.get('sent_to', '-')}")


def pay_log(data, number):
    for p in data["payments"]:
        if p["order"] == number:
            print(f"{p['amount']}\t{p['why']}")


def labels(data):
    for label in data["labels"]:
        print(f"{label['order']}\t{label['item']}\t{label['region']}")


READ = {"show": show, "pay-log": pay_log, "labels": labels}
CHANGE = {"pack": warehouse.pack, "ship": warehouse.ship, "cancel": orders.cancel}


def main(argv):
    name, args = (argv[0], argv[1:]) if argv else ("", [])
    data = store.load()
    try:
        if name in READ:
            READ[name](data, *args)
        elif name in CHANGE:
            CHANGE[name](data, *args)
            store.save(data)
            print("처리했습니다")
        else:
            print("사용법은 README.md 를 보세요", file=sys.stderr)
            return 2
    except orders.Refused as reason:
        print(reason, file=sys.stderr)
        return 1
    return 0
