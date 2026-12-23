import json
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "data.json"


def path():
    return Path(os.environ.get("APPROVAL_DATA", DEFAULT))


def load():
    return json.loads(path().read_text(encoding="utf-8"))


def save(data):
    path().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
