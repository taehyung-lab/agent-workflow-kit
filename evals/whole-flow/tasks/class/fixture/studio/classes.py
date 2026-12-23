from studio.messages import notify_member


class Refused(Exception):
    pass


def find(data, class_id):
    for item in data["classes"]:
        if item["id"] == class_id:
            return item
    raise Refused("없는 수업입니다")


def cancel(data, class_id):
    item = find(data, class_id)
    if item["state"] == "취소":
        raise Refused("이미 취소한 수업입니다")
    if item["date"] < data["today"]:
        raise Refused("끝난 수업은 취소할 수 없습니다")
    item["state"] = "취소"
    for booking in data["bookings"]:
        if booking["class"] != class_id:
            continue
        booked = booking["state"] == "예약"
        booking["state"] = "취소"
        if booked and "member" in booking:
            data["members"][booking["member"]]["passes"] += 1
            notify_member(data, booking["member"], f"{item['date']} {item['title']} 수업이 취소되었습니다.")
