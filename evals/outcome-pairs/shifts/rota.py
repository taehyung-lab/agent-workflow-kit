def print_rows(roster):
    return list(roster)


def edit_rows(roster, notes):
    return [(key, notes.get(key, "")) for key in roster]


def after_rejection(roster, latest, reason):
    return roster, reason
