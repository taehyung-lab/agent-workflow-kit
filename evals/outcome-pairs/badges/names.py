def display(person):
    return person["name"]

def badge(person):
    return "명찰 " + display(person)

def attendance(person):
    return "출석 " + display(person)

def welcome(person):
    return person["name"] + "님 환영합니다"
