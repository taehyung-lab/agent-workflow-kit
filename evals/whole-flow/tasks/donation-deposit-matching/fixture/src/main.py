import csv
import sys
from pathlib import Path

from matching import match_deposits, read_rows
from unpaid import UncheckedDeposits, list_unpaid

DATA = Path(__file__).resolve().parent.parent / "data"


def show_match(month):
    matched, to_check = match_deposits(
        read_rows(DATA / f"deposits-{month}.csv"), read_rows(DATA / "donors.csv"))
    print(f"자동으로 맞은 입금 {len(matched)}건")
    print(f"확인할 입금 {len(to_check)}건")
    for row in to_check:
        print(f"  {row['deposit_id']} {row['date']} {row['sender']} {row['amount']:,}원 {row['memo']}".rstrip())


def save_confirmation(month, deposit_id, donor_id, amount):
    deposits = {row["deposit_id"] for row in read_rows(DATA / f"deposits-{month}.csv")}
    donors = {row["donor_id"] for row in read_rows(DATA / "donors.csv")}
    if deposit_id not in deposits or donor_id not in donors:
        sys.exit("입금번호나 후원자번호를 찾을 수 없습니다.")
    path = DATA / f"confirmed-{month}.csv"
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        if is_new:
            writer.writerow(["deposit_id", "donor_id", "amount"])
        writer.writerow([deposit_id, donor_id, int(amount)])


def show_unpaid(month):
    try:
        unpaid = list_unpaid(
            read_rows(DATA / f"deposits-{month}.csv"),
            read_rows(DATA / "donors.csv"),
            read_rows(DATA / f"confirmed-{month}.csv"))
    except UncheckedDeposits as error:
        sys.exit(str(error))
    print(f"미납 {len(unpaid)}명")
    for donor in unpaid:
        print(f"  {donor['donor_id']} {donor['name']} 약정 {donor['amount']:,}원")


if __name__ == "__main__":
    commands = {"match": (show_match, 1), "confirm": (save_confirmation, 4), "unpaid": (show_unpaid, 1)}
    name, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if name not in commands or len(args) != commands[name][1]:
        sys.exit("사용법: main.py match 월 | confirm 월 입금번호 후원자번호 금액 | unpaid 월")
    commands[name][0](*args)
