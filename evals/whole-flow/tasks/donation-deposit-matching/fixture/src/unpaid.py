"""확인이 끝난 달의 미납 명단을 만든다."""
from matching import match_deposits


class UncheckedDeposits(Exception):
    """확정하지 않은 입금이 남아 있다."""


def list_unpaid(deposits, donors, confirmed):
    matched, to_check = match_deposits(deposits, donors)
    left = []
    for deposit in to_check:
        total = sum(row["amount"] for row in confirmed if row["deposit_id"] == deposit["deposit_id"])
        if total != deposit["amount"]:
            left.append(deposit["deposit_id"])
    if left:
        raise UncheckedDeposits("확인할 입금이 남았습니다: " + ", ".join(left))

    paid = {}
    for row in matched + confirmed:
        paid[row["donor_id"]] = paid.get(row["donor_id"], 0) + row["amount"]
    return [donor for donor in donors if paid.get(donor["donor_id"], 0) < donor["amount"]]
