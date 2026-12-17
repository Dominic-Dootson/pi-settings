#!/usr/bin/env python3
"""Draw the finding map: a tree of the files a PR changes, with the IDs of the findings in each.

Usage: finding_map.py --numstat FILE --anchors FILE [--full]

--numstat is the output of `git diff --numstat` on the review's diff range.
--anchors has one line per finding: ID<TAB>anchor path or none<TAB>Also-at paths, comma-separated.
Without --full, files with no findings collapse into one line per folder.
Prints plain text for a `txt` code block. Exit 2 on bad input.
"""
from __future__ import annotations

import argparse
import re
import sys

SEVERITIES = "BHMLN"
_RENAME_BRACES = re.compile(r"\{([^{}]*) => ([^{}]*)\}")
_ID = re.compile(r"^(?:R\d+-)?([BHMLN])(\d+)$")


def new_path(raw: str) -> str:
    """The new path of a numstat entry, which git writes as `a/{old => new}/b` or `old => new`."""
    if _RENAME_BRACES.search(raw):
        path = _RENAME_BRACES.sub(lambda m: m.group(2), raw)
        return re.sub(r"/{2,}", "/", path).strip("/")
    if " => " in raw:
        return raw.split(" => ", 1)[1]
    return raw


def parse_numstat(text: str) -> "list[tuple[str, int | None, int | None]]":
    files = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            raise ValueError(f"not a numstat line: {line!r}")
        added, deleted, raw = parts
        if added == "-" and deleted == "-":
            files.append((new_path(raw), None, None))
            continue
        if not (added.isdigit() and deleted.isdigit()):
            raise ValueError(f"not a numstat line: {line!r}")
        files.append((new_path(raw), int(added), int(deleted)))
    return files


def _strip_location(loc: str) -> str:
    loc = loc.strip().strip("`")
    return re.sub(r":\d+(?:-\d+)?$", "", loc)


def parse_anchors(text: str) -> "tuple[dict[str, list[str]], set[str]]":
    """Return ({path: [short IDs]}, {paths named only under Also at})."""
    ids: "dict[str, list[str]]" = {}
    also: "set[str]" = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            raise ValueError(f"not an anchors line: {line!r}")
        m = _ID.match(parts[0].strip())
        if not m:
            raise ValueError(f"not a finding ID: {parts[0]!r}")
        short = m.group(1) + m.group(2)
        anchor = _strip_location(parts[1])
        if anchor and anchor != "none":
            ids.setdefault(anchor, []).append(short)
        if len(parts) > 2:
            for loc in parts[2].split(","):
                path = _strip_location(loc)
                if path and path != "none":
                    also.add(path)
    return ids, also


def _id_key(short: str) -> "tuple[int, int]":
    return SEVERITIES.index(short[0]), int(short[1:])


class _Dir:
    def __init__(self):
        self.children: "dict[str, _Dir | _File]" = {}


class _File:
    def __init__(self, added, deleted, ids, also):
        self.added, self.deleted = added, deleted
        self.ids = sorted(ids, key=_id_key)
        self.also = also


def _rank(node) -> tuple:
    """Sort key: the most severe finding first, then files holding only Also-at locations."""
    if isinstance(node, _File):
        if node.ids:
            return (0,) + _id_key(node.ids[0])
        return (1, 0, 0) if node.also else (2, 0, 0)
    return min((_rank(c) for c in node.children.values()), default=(2, 0, 0))


def _count(node) -> int:
    if isinstance(node, _File):
        return 1
    return sum(_count(c) for c in node.children.values())


def _compress(name: str, node):
    """Join a folder that holds a single entry with that entry: `src/` + `pkg/` is `src/pkg/`."""
    while isinstance(node, _Dir) and len(node.children) == 1:
        child_name, child = next(iter(node.children.items()))
        name, node = name + child_name, child
    return name, node


def _stats(f: _File) -> str:
    if f.added is None:
        return "bin"
    return f"+{f.added} −{f.deleted}"


def render(files, ids: "dict[str, list[str]]", also: "set[str]", full: bool = False) -> str:
    root = _Dir()
    total_add = total_del = 0
    for path, added, deleted in files:
        parts = path.split("/")
        node = root
        for part in parts[:-1]:
            nxt = node.children.get(part + "/")
            if not isinstance(nxt, _Dir):
                nxt = _Dir()
                node.children[part + "/"] = nxt
            node = nxt
        node.children[parts[-1]] = _File(added, deleted, ids.get(path, []), path in also)
        total_add += added or 0
        total_del += deleted or 0
    n = len(files)
    header = f"Finding map: {n} file{'' if n == 1 else 's'}, +{total_add} −{total_del}"

    rows: "list[tuple[str, _File | None, str]]" = []  # (label, file or None, plain text)

    def walk(node: _Dir, prefix: str, top: bool):
        entries = [_compress(name, child) for name, child in node.children.items()]
        shown = [e for e in entries if full or _rank(e[1])[0] < 2]
        hidden = sum(_count(e[1]) for e in entries if e not in shown)
        shown.sort(key=lambda e: (_rank(e[1]), e[0]))
        items = [(name, child) for name, child in shown]
        if hidden:
            items.append((f"… {hidden} file{'' if hidden == 1 else 's'}, no findings", None))
        for i, (name, child) in enumerate(items):
            last = i == len(items) - 1
            if top:
                label, child_prefix = name, ""
            else:
                label = prefix + ("└── " if last else "├── ") + name
                child_prefix = prefix + ("    " if last else "│   ")
            if child is None or isinstance(child, _Dir):
                rows.append((label, None, ""))
                if isinstance(child, _Dir):
                    walk(child, child_prefix, False)
            else:
                marks = " ".join(child.ids) if child.ids else ("(also)" if child.also else "")
                rows.append((label, child, marks))

    walk(root, "", True)
    file_rows = [r for r in rows if r[1] is not None]
    name_w = max((len(r[0]) for r in file_rows), default=0) + 2
    stat_w = max((len(_stats(r[1])) for r in file_rows), default=0)
    out = [header]
    for label, f, marks in rows:
        if f is None:
            out.append(label)
            continue
        line = label.ljust(name_w) + _stats(f).ljust(stat_w)
        if marks:
            line += "   " + marks
        out.append(line.rstrip())
    return "\n".join(out)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(prog="finding_map.py", description=__doc__)
    p.add_argument("--numstat", required=True)
    p.add_argument("--anchors", required=True)
    p.add_argument("--full", action="store_true")
    try:
        args = p.parse_args(argv)
        with open(args.numstat, encoding="utf-8") as fh:
            files = parse_numstat(fh.read())
        with open(args.anchors, encoding="utf-8") as fh:
            ids, also = parse_anchors(fh.read())
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except (OSError, ValueError) as e:
        print(f"finding_map: {e}", file=sys.stderr)
        return 2
    print(render(files, ids, also, full=args.full))
    return 0


if __name__ == "__main__":
    sys.exit(main())
