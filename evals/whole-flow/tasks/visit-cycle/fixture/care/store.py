"""계약과 방문 자료를 읽고 쓴다."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class Store:
    def __init__(self, data_dir=DATA_DIR):
        self.data_dir = Path(data_dir)
        self.contracts = self._read("contracts.json")
        self.visits = self._read("visits.json")

    def _read(self, name):
        return json.loads((self.data_dir / name).read_text(encoding="utf-8"))

    def save(self):
        for name, rows in (("contracts.json", self.contracts), ("visits.json", self.visits)):
            lines = ",\n".join("  " + json.dumps(row, ensure_ascii=False) for row in rows)
            (self.data_dir / name).write_text(f"[\n{lines}\n]\n", encoding="utf-8")

    def contract(self, contract_id):
        for row in self.contracts:
            if row["id"] == contract_id:
                return row
        raise KeyError(f"없는 계약입니다: {contract_id}")

    def visit(self, visit_id):
        for row in self.visits:
            if row["id"] == visit_id:
                return row
        raise KeyError(f"없는 방문입니다: {visit_id}")

    def next_visit_id(self):
        last = max((int(row["id"][2:]) for row in self.visits), default=0)
        return f"V-{last + 1:03d}"
