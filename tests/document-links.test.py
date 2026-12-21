"""Check repository-relative Markdown links and heading fragments without network access."""
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def references(documents, files):
    headings = {}
    links = []
    for path, text in documents.items():
        titles = headings[path] = set()
        fence = None
        for number, line in enumerate(text.splitlines(), 1):
            if fence:
                if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                    fence = None
                continue
            opening = re.match(r"\s*(`{3,}|~{3,})", line)
            if opening:
                fence = opening.group(1)
                continue
            title = re.match(r"^#{1,6}\s+(.+)", line)
            if title:
                base = re.sub(r"[^\w -]", "", title.group(1).strip().lower()).replace(" ", "-")
                slug = base
                suffix = 0
                while slug in titles:
                    suffix += 1
                    slug = f"{base}-{suffix}"
                titles.add(slug)
            line = re.sub(r"`[^`]*`", "", line)
            targets = re.findall(r"\]\(([^)\s]+)", line)
            targets.extend(re.findall(r"^\[[^]]+\]:\s*(\S+)", line))
            for target in targets:
                url = urlsplit(target)
                if not url.scheme and not url.netloc:
                    links.append((path, number, url))

    directories = {str(parent) for file in files for parent in Path(file).parents}
    errors = []
    for path, number, url in links:
        destination = unquote(url.path)
        if destination:
            destination = posixpath.normpath(posixpath.join(posixpath.dirname(path), destination))
        else:
            destination = path
        if destination not in files and destination not in directories:
            reason = "missing path"
        elif url.fragment and destination in headings and unquote(url.fragment) not in headings[destination]:
            reason = "missing heading"
        else:
            continue
        errors.append(f"{path}:{number}: {reason}: {url.geturl()}")
    return links, errors


def check_examples():
    files = {"README.md", "docs/start.md"}
    docs = {"README.md": "[시작](docs/start.md#첫-설치)\n```\n[x](old.md)\n```",
            "docs/start.md": "# 첫 설치\n[홈](../README.md)"}
    links, errors = references(docs, files)
    if errors or len(links) != 2:
        raise AssertionError((links, errors))
    for old in ["docs/removed.md", "docs/start.md#이전"]:
        changed = docs.copy()
        changed["README.md"] = f"[시작]({old})"
        if len(references(changed, files)[1]) != 1:
            raise AssertionError(old)


if __name__ == "__main__":
    check_examples()
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    files = {path for path in tracked if path and (ROOT / path).is_file()}
    documents = {path: (ROOT / path).read_text(encoding="utf-8")
                 for path in sorted(files) if path.endswith(".md")}
    links, errors = references(documents, files)
    print(f"{len(documents)} documents, {len(links)} local links, {len(errors)} errors")
    if errors:
        sys.exit("\n".join(errors))
