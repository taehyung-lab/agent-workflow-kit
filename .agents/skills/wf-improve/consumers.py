"""Enumerate candidate consumers of a named JS/TS import without executing the project."""
import argparse
from collections import defaultdict, deque
import json
import os
from pathlib import Path
import re

EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts")
SKIP = {".git", ".agents", "node_modules", "dist", "build", ".next", "coverage"}
IMPORT = re.compile(
    r"""^[ \t]*(?:import|export)\s+(?P<names>(?:[\w$]+\s*,\s*)?\{[^}]*\}|\*\s+as\s+[\w$]+|[\w$*]+)\s*from\s*['"](?P<path>[^'"\n]+)['"]""", re.M)


# A value from a second object can change whether an operation remains available.
# This is a location hint, never a claim of data flow or a defect.
PAIR = re.compile(
    r"\b([\w$]+)(?:\??\.[\w$]+)+\s*(?:[!=]==?|[<>]=?|[-+*/])\s*([\w$]+)\??\.[\w$]+"
)


def files(root, unchecked):
    def fail(error):
        raise error
    for parent, dirs, names in os.walk(root, onerror=fail):
        base = Path(parent)
        dirs[:] = [d for d in dirs if d not in SKIP and not (base / d).is_symlink()]
        for name in names:
            path = base / name
            if path.suffix not in EXTENSIONS:
                continue
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file():
                unchecked.add(rel)
                continue
            yield rel


def resolve(owner, spec, inventory):
    # Resolve only names in the inventory. Never open a path supplied by an import.
    name = spec[2:] if spec.startswith("@/") else os.path.join(os.path.dirname(owner), spec)
    name = os.path.normpath(name)
    stem, ext = os.path.splitext(name)
    if name in inventory:
        return name
    if ext in (".js", ".jsx", ".mjs"):
        name = stem
    for prefix in (name, name + "/index"):
        for suffix in EXTENSIONS:
            if prefix + suffix in inventory:
                return prefix + suffix


def joins(start, users):
    """Keep one shortest path per first hop and show where separate paths first meet."""
    queue = deque([[start, child] for child in sorted(users[start]) if child != start])
    paths = defaultdict(dict)
    while queue:
        path = queue.popleft()
        end, first = path[-1], path[1]
        if first in paths[end]:
            continue
        paths[end][first] = path
        for child in sorted(users[end]):
            if child != start and first not in paths[child]:
                queue.append(path + [child])
    found = {}
    for end, choices in paths.items():
        routes = list(choices.values())
        for i, left in enumerate(routes):
            for right in routes[i + 1:]:
                if not set(left[1:-1]).intersection(right[1:-1]):
                    found[end] = [left, right]
                    break
            if end in found:
                break
    return {"reachable": len(paths), "joins": found}


def scan(root, source, symbol):
    unchecked = set()
    inventory = set(files(root, unchecked))
    if source not in inventory:
        raise ValueError("source must be a regular JS/TS file under root")
    users = defaultdict(set)
    direct = set()
    comparisons = {}
    for owner in sorted(inventory):
        try:
            text = (root / owner).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            unchecked.add(owner)
            continue
        if re.search(r"\b(?:import|require)\s*\(", text):
            unchecked.add(owner)
        lines = [i for i, line in enumerate(text.splitlines(), 1)
                 if any(a != b for a, b in PAIR.findall(line))]
        if lines:
            comparisons[owner] = lines
        for item in IMPORT.finditer(text):
            spec = item['path']
            if not spec.startswith(("./", "../", "@/")):
                continue
            target = resolve(owner, spec, inventory)
            if not target:
                unchecked.add(owner)
                continue
            users[target].add(owner)
            if target == source:
                names = item['names']
                if '*' in names:
                    unchecked.add(owner)
                elif '{' in names and any(part.strip().split()[:1] == [symbol]
                                          for part in names.split('{')[1].split('}')[0].split(',')):
                    direct.add(owner)
    branches = {p: joins(p, users) for p in sorted(direct)}
    meetings = {name for branch in branches.values() for name in branch["joins"]}
    return {"files": len(inventory), "branches": branches,
            "comparisons": {p: comparisons[p] for p in sorted(meetings & comparisons.keys())},
            "unchecked": sorted(unchecked)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('source')
    parser.add_argument('symbol')
    args = parser.parse_args()
    try:
        result = scan(args.root, args.source, args.symbol)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['branches'] else 1)
