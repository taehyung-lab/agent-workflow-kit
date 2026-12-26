import json, sys
from pathlib import Path
DB = Path("todos.json")
def main(argv):
    items = json.loads(DB.read_text()) if DB.exists() else []
    if argv[:1] == ["add"]:
        items.append({"title": argv[1], "done": True})
    DB.write_text(json.dumps(items, ensure_ascii=False))
if __name__ == "__main__":
    main(sys.argv[1:])
