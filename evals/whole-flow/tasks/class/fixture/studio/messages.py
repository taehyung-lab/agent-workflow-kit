def send(data, phone, text):
    data["outbox"].append({"to": phone, "text": text})


def notify_member(data, member_id, text):
    member = data["members"][member_id]
    if member["sms"]:
        send(data, member["phone"], text)
