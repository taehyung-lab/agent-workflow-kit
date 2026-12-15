def needs_reason(status):
    return status == "blocked"


def new_ticket(selection, reason):
    status = selection.strip()
    if needs_reason(status) and not reason.strip():
        return None, "사유 필요"
    if status == "open":
        return (status, None), "입장 가능"
    return (status, reason.strip()), "입장 제한"


def edit_ticket(selection, reason):
    status = selection.strip()
    if needs_reason(status) and not reason.strip():
        return None, "사유 필요"
    if status == "open":
        return (status, None), "입장 가능"
    return (status, reason.strip()), "입장 제한"


def outlet_options(rows):
    return [(row["id"], row["name"]) for row in rows]


def new_outlets(rows):
    return outlet_options(rows)


def edit_outlets(rows):
    return outlet_options(rows)


def save_changes(saved, draft, send):
    failed = []
    for key, value in draft.items():
        if saved[key] != value:
            if send(key, value):
                saved[key] = value
            else:
                failed.append(key)
    return failed
