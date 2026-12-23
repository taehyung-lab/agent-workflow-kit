from src.errors import Refused


def person(data, who):
    if who not in data["people"]:
        raise Refused(f"없는 사번입니다: {who}")
    return data["people"][who]


def lead_for(data, who):
    """who 의 신청을 결재할 팀장. 팀장 본인이면 상위 팀의 팀장이다."""
    team = data["teams"][person(data, who)["team"]]
    if team["lead"] == who and team["parent"]:
        team = data["teams"][team["parent"]]
    return team["lead"]
