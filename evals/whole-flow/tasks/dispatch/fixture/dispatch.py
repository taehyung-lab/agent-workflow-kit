def destination(ticket):
    if ticket["type"] == "visitor":
        return ticket["desk"]
    return ticket.get("transfer", ticket["desk"])

for kind in ["staff", "visitor"]:
    assert destination(dict(type=kind, desk="East")) == "East"
