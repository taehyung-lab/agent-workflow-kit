def export(data, month):
    rows = ["번호,종류,신청자,금액,결과,승인자,처리일"]
    for r in data["requests"]:
        if r["decided_on"] and r["decided_on"].startswith(month):
            rows.append(",".join(str(v) for v in (r["id"], r["kind"], r["by"], r["amount"], r["state"], r["approver"], r["decided_on"])))
    return rows
