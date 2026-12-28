def choose(start, kind, current, automatic):
    if start is None:
        return None
    return start - {"regular": 30, "early": 60}[kind]
