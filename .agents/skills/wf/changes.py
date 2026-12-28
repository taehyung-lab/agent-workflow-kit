"""Compare stable, named observations with explicitly authorized replacements."""
import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path


def same_value(left, right):
    # Python considers False equal to 0 even inside lists and objects.
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_value(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same_value(x, y) for x, y in zip(left, right))
    return left == right


def compare(before, after, approved):
    if not before:
        return {"error": "기준 관찰 없음"}
    differences = {}
    for name in sorted(before.keys() | after.keys() | approved.keys()):
        if name not in before or name not in after:
            differences[name] = "변경 전 관찰 없음" if name not in before else "변경 후 관찰 없음"
            continue
        expected = approved.get(name, before[name])
        if not same_value(expected, after[name]):
            differences[name] = "승인 결과 불일치" if name in approved else "범위 밖 변화"
    return differences


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("중복 항목")
    return values


def reject_constant(_):
    raise ValueError("유한한 숫자 필요")


def load(path):
    values = json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields,
        parse_float=Decimal, parse_constant=reject_constant,
    )
    if not isinstance(values, dict) or any(not name.strip() for name in values):
        raise ValueError("이름이 있는 JSON 객체 필요")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("before", "after", "approved"):
        parser.add_argument(label, type=Path)
    parser.add_argument("--challenge", nargs=2, action="append", default=[],
                        metavar=("OBSERVATION", "MUTANT"))
    args = parser.parse_args()
    try:
        before, after, approved = map(load, (args.before, args.after, args.approved))
        differences = compare(before, after, approved)
        for index, (name, path) in enumerate(args.challenge, 1):
            mutant = load(Path(path))
            if mutant.keys() != before.keys() or name not in before:
                differences.setdefault(name, f"오류 사본 {index} 관찰 범위 불일치")
            elif name not in compare(before, mutant, approved):
                differences.setdefault(name, f"오류 사본 {index}에서 지정한 차이 없음")
    except (ValueError, OSError, RecursionError, InvalidOperation) as exc:
        print(f"비교 불가 ({type(exc).__name__})", file=sys.stderr)
        return 2
    print(json.dumps(differences, ensure_ascii=False).encode("utf-8", "backslashreplace").decode())
    return int(bool(differences))


if __name__ == "__main__":
    sys.exit(main())
