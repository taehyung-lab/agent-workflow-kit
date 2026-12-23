"""방문점검 일정을 만들고 바꾼다."""
import calendar
from datetime import date, timedelta

from care.products import cycle_months


def add_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _add_visit(store, contract, base_date):
    due = add_months(base_date, cycle_months(contract["product"]))
    visit = {
        "id": store.next_visit_id(),
        "contract": contract["id"],
        "base_date": base_date.isoformat(),
        "due_date": due.isoformat(),
        "time": None,
        "status": "예정",
    }
    store.visits.append(visit)
    return visit


def install(store, contract_id, customer, product, installed_on):
    """새 계약을 등록하고 첫 방문을 잡는다."""
    contract = {
        "id": contract_id,
        "customer": customer,
        "product": product,
        "installed_on": installed_on.isoformat(),
    }
    visit = _add_visit(store, contract, installed_on)
    store.contracts.append(contract)
    return visit


def confirm(store, visit_id, day, time):
    """고객과 정한 날짜와 시간을 적는다."""
    visit = store.visit(visit_id)
    if visit["status"] == "완료":
        raise ValueError("이미 완료한 방문입니다")
    visit.update(due_date=day.isoformat(), time=time, status="확정")
    return visit


def complete(store, visit_id, done_on):
    """점검을 완료로 바꾸고 다음 방문을 잡는다."""
    visit = store.visit(visit_id)
    if visit["status"] == "완료":
        raise ValueError("이미 완료한 방문입니다")
    visit.update(status="완료", done_on=done_on.isoformat())
    return _add_visit(store, store.contract(visit["contract"]), done_on)


def visit_list(store, today, days=14):
    """오늘부터 days일 안의 방문과 지연된 방문을 날짜 순서로 돌려준다."""
    until = today + timedelta(days=days)
    rows = []
    for visit in store.visits:
        due = date.fromisoformat(visit["due_date"])
        if visit["status"] == "완료" or due > until:
            continue
        contract = store.contract(visit["contract"])
        rows.append({
            "visit": visit["id"],
            "customer": contract["customer"],
            "product": contract["product"],
            "due_date": visit["due_date"],
            "time": visit["time"],
            "status": "지연" if due < today else visit["status"],
        })
    return sorted(rows, key=lambda row: (row["due_date"], row["visit"]))


def certificate(store, done_visit, next_visit):
    """고객에게 주는 점검 확인서 문구."""
    contract = store.contract(done_visit["contract"])
    return (
        f"{contract['customer']} 고객님 {contract['product']} 점검 확인서\n"
        f"점검일 {done_visit['done_on']} / 점검 주기 {cycle_months(contract['product'])}개월\n"
        f"다음 예정일 {next_visit['due_date']}"
    )
