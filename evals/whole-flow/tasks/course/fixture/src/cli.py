import sys

from src import courses, entries, nightly, store


def show_list(data):
    for course_id, c in data["courses"].items():
        print(f"{course_id}\t{c['title']}\t마감 {c['deadline']}\t{'마감' if c['closed'] else '접수중'}\t과제 {c['assignment_due']}")


def show_course(data, course_id):
    courses.find(data, course_id)
    for label, state in (("신청", "confirmed"), ("대기", "waiting")):
        print(label + "\t" + ",".join(e["user"] for e in entries.of(data, course_id, state)))


def show_outbox(data):
    for m in data["outbox"]:
        print(f"{m['on']}\t{m['to']}\t{m['course']}\t{m['text']}")


READ = {"list": show_list, "show": show_course, "outbox": show_outbox}
CHANGE = {
    "open": courses.open_course,
    "assignment-due": courses.change_assignment_due,
    "apply": entries.apply,
    "cancel": entries.cancel,
    "nightly": nightly.run,
}


def main(argv):
    name, args = (argv[0], argv[1:]) if argv else ("", [])
    data = store.load()
    try:
        if name in READ:
            READ[name](data, *args)
        elif name in CHANGE:
            CHANGE[name](data, *args)
            store.save(data)
            print("처리했습니다")
        else:
            print("사용법은 README.md 를 보세요", file=sys.stderr)
            return 2
    except courses.Refused as reason:
        print(reason, file=sys.stderr)
        return 1
    return 0
