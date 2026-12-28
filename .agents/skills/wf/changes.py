"""Compare stable, named observations with explicitly authorized replacements."""
import argparse
import json
import sys
from pathlib import Path


def compare(before, after, approved):
    if not before:
        return {"error": "기준 관찰 없음"}
    differences = {}
    for name in sorted(before.keys() | after.keys() | approved.keys()):
        if name not in before or name not in after:
            differences[name] = "변경 전 관찰 없음" if name not in before else "변경 후 관찰 없음"
            continue
        expected = approved.get(name, before[name])
        if json.dumps(expected, sort_keys=True, allow_nan=False) != json.dumps(
            after[name], sort_keys=True, allow_nan=False
        ):
            differences[name] = "승인 결과 불일치" if name in approved else "범위 밖 변화"
    return differences


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("중복 항목")
    return values


def load(path):
    values = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(values, dict) or any(not name.strip() for name in values):
        raise ValueError("이름이 있는 JSON 객체 필요")
    json.dumps(values, allow_nan=False)
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("before", "after", "approved"):
        parser.add_argument(label, type=Path)
    args = parser.parse_args()
    try:
        differences = compare(load(args.before), load(args.after), load(args.approved))
    except (ValueError, OSError, RecursionError) as exc:
        print(f"비교 불가 ({type(exc).__name__})", file=sys.stderr)
        return 2
    print(json.dumps(differences, ensure_ascii=False))
    return int(bool(differences))


if __name__ == "__main__":
    sys.exit(main())
