import json
import os
from pathlib import Path


def path():
    return Path(os.environ.get("STUDIO_DATA", Path(__file__).resolve().parent.parent / "data.json"))


def load():
    return json.loads(path().read_text(encoding="utf-8"))


def save(data):
    path().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
