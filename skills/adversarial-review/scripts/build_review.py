#!/usr/bin/env python3
"""Build a review round's posts from the reconciled review.

  build_review.py file --out FILE COMMON
      The review file: a header, the full finding map, and the reconciled review with every
      path:line linked to the reviewed head.
  build_review.py post --summary FILE --review FILE (--file-commit SHA | --no-review-file)
                       --notion URL|unavailable|not-linked|pending
                       [--prev FILE] [--fixed FILE] [--replies DIR] COMMON
      The PR summary, the review JSON for `gh api .../pulls/{pr}/reviews --input`, and one
      reply per earlier finding (with --prev and --replies).

COMMON: --reconciled FILE --pr N --repo OWNER/NAME --round R --mode review|fix|light
        --reviewed SHA --critic NAME:KIND [--critic NAME:KIND] --ci TEXT --numstat FILE
        --diff FILE [--notes FILE] [--since SHA]

--diff is the review's diff, written with `--src-prefix=a/ --dst-prefix=b/`.
The finding map puts each finding where its inline comment goes, else at its Anchor.
--fixed has one line per finding the fixer fixed: ID<TAB>commit.
Exit 0 on success, 2 on bad input (the reason on stderr).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import finding_map  # noqa: E402

SUMMARY_CAP = 10_000
IMPACT_CAP = 140
LETTERS = "BHMLN"
SEVERITY_LETTER = {"BLOCKING": "B", "HIGH": "H", "MEDIUM": "M", "LOW": "L", "NIT": "N"}
WORDS = {"B": "blocking", "H": "high", "M": "medium", "L": "low", "N": "nit"}
MODE_LABEL = {"review": "review mode", "fix": "fix mode", "light": "light review"}
NOTION_STATES = {"unavailable": "Notion: unavailable", "not-linked": "Notion: not linked",
                 "pending": "Notion: pending"}
VERDICTS = ("PASS", "NOT READY TO MERGE", "PASS (light)")

_HEADING = re.compile(r"^### (R(\d+)-([BHMLN])(\d+)) · (.+?)\s*$")
_TAG = re.compile(r"\((R\d+-[BHMLN]\d+)\)\s*$")
_FIELD = re.compile(r"^\s*- ([A-Z][A-Za-z ]*?): ?(.*)$")
_COUNTS = re.compile(r"^Counts: B (\d+) / H (\d+) / M (\d+) / L (\d+) / N (\d+)\s*$", re.M)
_LOCATION = re.compile(r"^((?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]*):(\d+)(?:-(\d+))?$")
_PATH = (r"(?<![\w/.:\-\[`])(?P<path>(?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]*)"
         r":(?P<a>\d+)(?:-(?P<b>\d+))?(?![\w:])")
_TOKEN = re.compile(r"(?P<code>(?P<ticks>`+)(?P<inner>.+?)(?P=ticks))"
                    r"|(?P<link>\[[^\]]*\]\([^)]*\))"
                    r"|(?P<url>https?://[^\s)>\]]+)|" + _PATH)


class BadInput(ValueError):
    pass


class Finding:
    def __init__(self, fid, rnd, letter, title):
        self.id, self.round, self.letter, self.title = fid, rnd, letter, title
        m = _TAG.search(title)
        self.earlier = m.group(1) if m else None
        self.heading = f"{fid} · {title}"
        self.fields: "dict[str, str]" = {}


class Review:
    def __init__(self):
        self.verdict = ""
        self.counts: "dict[str, int]" = {}
        self.items: "list[tuple[str, str]]" = []
        self.findings: "list[Finding]" = []
        self.sections: "list[tuple[str, str]]" = []  # (heading line, body)


def _split_sections(text: str) -> "tuple[str, list[tuple[str, str]]]":
    """Split at `## ` headings outside code fences: (preamble, [(heading, body)])."""
    pre: "list[str]" = []
    sections: "list[tuple[str, list[str]]]" = []
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            fence = stripped[:3]
        elif fence is not None and stripped.startswith(fence):
            fence = None
        elif fence is None and line.startswith("## "):
            sections.append((line, []))
            continue
        (sections[-1][1] if sections else pre).append(line)
    return "\n".join(pre), [(h, "\n".join(b)) for h, b in sections]


def _cells(row: str) -> "list[str]":
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", row)]


def parse_review(text: str) -> Review:
    r = Review()
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    if not first.startswith("VERDICT: "):
        raise BadInput("the reconciled review has no VERDICT: first line")
    r.verdict = first[len("VERDICT: "):].strip()
    if r.verdict not in VERDICTS:
        raise BadInput(f"unknown verdict {r.verdict!r}")
    m = _COUNTS.search(text)
    if not m:
        raise BadInput("the reconciled review has no Counts: B n / H n / M n / L n / N n line")
    r.counts = dict(zip(LETTERS, (int(g) for g in m.groups())))
    _, r.sections = _split_sections(text)
    for heading, body in r.sections:
        name = heading[3:].strip()
        if name == "Success criteria":
            rows = [ln for ln in body.splitlines() if ln.strip().startswith("|")]
            for row in rows[2:]:
                cells = _cells(row)
                if len(cells) >= 2:
                    r.items.append((cells[0], cells[1]))
        elif name == "Violations":
            current = None
            last_key = None
            for line in body.splitlines():
                h = _HEADING.match(line)
                if h:
                    current = Finding(h.group(1), int(h.group(2)), h.group(3), h.group(5))
                    r.findings.append(current)
                    last_key = None
                    continue
                if current is None:
                    continue
                f = _FIELD.match(line)
                if f:
                    last_key = f.group(1)
                    current.fields[last_key] = f.group(2).strip()
                elif line.strip() and last_key:
                    current.fields[last_key] += " " + line.strip()
    return r


def validate(r: Review, rnd: int, mode: str) -> None:
    seen = set()
    actual = dict.fromkeys(LETTERS, 0)
    for f in r.findings:
        if f.round != rnd:
            raise BadInput(f"{f.id}: its round is {f.round}, expected round {rnd}")
        if f.id in seen:
            raise BadInput(f"{f.id}: duplicate finding ID")
        seen.add(f.id)
        sev = f.fields.get("Severity", "").split(" ", 1)[0].strip()
        if SEVERITY_LETTER.get(sev) != f.letter:
            raise BadInput(f"{f.id}: its severity is {sev or 'missing'}, which doesn't match "
                           f"the letter {f.letter}")
        bad = location_errors(f)
        if bad:
            raise BadInput("; ".join(bad) + ". Write each location as path:line, or none")
        actual[f.letter] += 1
    if actual != r.counts:
        raise BadInput(f"the Counts line says {_counts_line(r.counts)}, the violations give "
                       f"{_counts_line(actual)}")
    if r.verdict == "PASS (light)" and mode != "light":
        raise BadInput("the verdict PASS (light) is only for a light review")
    blocks = actual["B"] + actual["H"] > 0 or any(s == "not met" for _, s in r.items)
    if blocks and r.verdict != "NOT READY TO MERGE":
        raise BadInput(f"the verdict is {r.verdict}, but a B or H finding or an unmet "
                       "Done-when item means NOT READY TO MERGE")
    # A light review carries the Done-when states over without a table, so an unmet item
    # from the earlier round can keep NOT READY TO MERGE with no B or H finding.
    if not blocks and r.verdict == "NOT READY TO MERGE" and mode != "light":
        raise BadInput("the verdict is NOT READY TO MERGE with no B or H finding and no unmet "
                       "Done-when item")


def _counts_line(c: "dict[str, int]") -> str:
    return "Counts: " + " / ".join(f"{k} {c[k]}" for k in LETTERS)


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation removed, spaces to hyphens."""
    text = heading.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def code_span(text: str) -> str:
    runs = [len(m) for m in re.findall(r"`+", text)]
    if not runs:
        return f"`{text}`"
    ticks = "`" * (max(runs) + 1)
    return f"{ticks} {text} {ticks}"


def parse_hunks(diff: str) -> "dict[str, list[tuple[int, int]]]":
    """Right-side line ranges of each file's hunks, keyed by the new path."""
    hunks: "dict[str, list[tuple[int, int]]]" = {}
    path = None
    old_left = new_left = 0
    for line in diff.splitlines():
        if old_left > 0 or new_left > 0:
            tag = line[:1]
            if tag == " " or line == "":
                old_left -= 1
                new_left -= 1
            elif tag == "-":
                old_left -= 1
            elif tag == "+":
                new_left -= 1
            continue
        if line.startswith("+++ "):
            target = line[4:].strip()
            if target.startswith('"') and target.endswith('"'):
                target = target[1:-1]
            path = None if target == "/dev/null" else (
                target[2:] if target.startswith("b/") else target)
            continue
        m = re.match(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if m and path is not None:
            old_left = int(m.group(1)) if m.group(1) is not None else 1
            start = int(m.group(2))
            new_left = int(m.group(3)) if m.group(3) is not None else 1
            if new_left > 0:
                hunks.setdefault(path, []).append((start, start + new_left - 1))
    return hunks


def in_hunk(hunks, path: str, line: int) -> bool:
    return any(a <= line <= b for a, b in hunks.get(path, []))


_LINKED = re.compile(r"^\[([^\]]+)\]\([^)\s]+\)$")
# An Anchor or Also-at entry is meant to be a location, so files without an extension
# (Dockerfile, Makefile) count too; linkify keeps the stricter _LOCATION for prose.
_FIELD_LOCATION = re.compile(r"^((?:[\w.-]+/)*[\w.-]*[A-Za-z][\w.-]*):(\d+)(?:-(\d+))?$")


def _plain(text: str) -> str:
    """`path:line`, [path:line](url) or path:line, as plain path:line.

    Critics copy the review file's style, where every path:line is a link.
    """
    text = text.strip().strip("`").strip()
    m = _LINKED.match(text)
    return m.group(1).strip().strip("`").strip() if m else text


def _location(text: str):
    plain = _plain(text)
    m = _FIELD_LOCATION.match(plain)
    return (m.group(1), int(m.group(2)), plain) if m else None


def location_errors(f: "Finding") -> "list[str]":
    """Every Anchor and Also-at entry must read as path:line (or none): never drop one silently."""
    errors = []
    anchor = f.fields.get("Anchor", "none")
    if _plain(anchor).lower() != "none" and _location(anchor) is None:
        errors.append(f"{f.id}: its Anchor {anchor.strip()!r} is not a path:line or none")
    for part in f.fields.get("Also at", "none").split(","):
        if _plain(part).lower() in ("", "none"):
            continue
        if _location(part) is None:
            errors.append(f"{f.id}: its Also at entry {part.strip()!r} is not a path:line")
    return errors


def _locations(f: Finding) -> "list[tuple[str, int, str]]":
    locs = []
    anchor = f.fields.get("Anchor", "none")
    if _plain(anchor).lower() != "none":
        loc = _location(anchor)
        if loc:
            locs.append(loc)
    for part in f.fields.get("Also at", "none").split(","):
        if _plain(part).lower() in ("", "none"):
            continue
        loc = _location(part)
        if loc and loc not in locs:
            locs.append(loc)
    return locs


def _path_of(field: str) -> str:
    loc = _location(field)
    return loc[0] if loc else "none"


def linkify(text: str, repo: str, sha: str) -> str:
    """Link every path:line outside code blocks, links and headings to blob/{sha}/path#L{n}."""
    def url(path, a, b):
        frag = f"#L{a}" + (f"-L{b}" if b else "")
        return f"https://github.com/{repo}/blob/{sha}/{path}{frag}"

    def sub(m):
        if m.group("code"):
            inner = m.group("inner").strip()
            loc = _LOCATION.match(inner)
            if loc:
                return f"[{m.group(0)}]({url(loc.group(1), loc.group(2), loc.group(3))})"
            return m.group(0)
        if m.group("link") or m.group("url"):
            return m.group(0)
        return f"[{m.group(0)}]({url(m.group('path'), m.group('a'), m.group('b'))})"

    out = []
    fence = None
    for line in text.split("\n"):
        stripped = line.lstrip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            fence = stripped[:3]
        elif fence is not None and stripped.startswith(fence):
            fence = None
        elif fence is None and not stripped.startswith("#"):
            line = _TOKEN.sub(sub, line)
        out.append(line)
    return "\n".join(out)


def _critics(args) -> "list[tuple[str, str]]":
    out = []
    for c in args.critic:
        name, sep, kind = c.rpartition(":")
        name, kind = name.strip(), kind.strip()
        if not sep or not name or not kind:
            raise BadInput(f"--critic needs NAME:FAMILY (e.g. gpt-6.3-astra:OpenAI), got {c!r}")
        out.append((name, kind))
    if args.mode == "light" and len(out) != 1:
        raise BadInput("a light review has exactly one --critic")
    return out


def _critics_line(args, critics) -> str:
    named = ", ".join(f"`{n}` ({k})" for n, k in critics)
    if args.mode == "light":
        return f"Critic: {named}, single critic, no reconciler."
    return f"Critics: {named}."


def _notes(args) -> "list[str]":
    if not args.notes:
        return []
    with open(args.notes, encoding="utf-8") as fh:
        return [ln.rstrip() for ln in fh.read().splitlines() if ln.strip()]


def anchors_tsv(r: Review, hunks) -> str:
    """finding_map.py's anchors: each finding at its resolved location, else at its Anchor."""
    rows = []
    for f in r.findings:
        loc, others = resolve(f, hunks)
        anchor = loc[0] if loc else _path_of(f.fields.get("Anchor", "none"))
        also = sorted({o[0] for o in others} - {anchor})
        rows.append(f"{f.id}\t{anchor}\t{','.join(also)}")
    return "\n".join(rows) + "\n"


def _map(r: Review, args, hunks, full: bool) -> str:
    with open(args.numstat, encoding="utf-8") as fh:
        files = finding_map.parse_numstat(fh.read())
    ids, also = finding_map.parse_anchors(anchors_tsv(r, hunks))
    return finding_map.render(files, ids, also, full=full)


def _file_path(args) -> str:
    return f"docs/reviews/pr-{args.pr}/round-{args.round}.md"


def build_file(r: Review, args, hunks) -> str:
    critics = _critics(args)
    head = [f"# Review of #{args.pr}, round {args.round}", "",
            f"- PR: https://github.com/{args.repo}/pull/{args.pr}",
            f"- Reviewed head: `{args.reviewed}`"]
    if args.since:
        head.append(f"- Commits since: `{args.since}`")
    head += [f"- Mode: {MODE_LABEL[args.mode]}",
             "- " + _critics_line(args, critics)
             + ("" if args.mode == "light" else " Reconciled by `ttl:review-reconciler`."),
             f"- CI: {args.ci.rstrip('.')}"]
    head += [f"- {n}" for n in _notes(args)]
    head += ["", f"VERDICT: {r.verdict}", "", _counts_line(r.counts), "", "## Finding map", "",
             "```txt", _map(r, args, hunks, full=True), "```", ""]
    body = []
    for heading, text in r.sections:
        if heading[3:].strip() == "Notion requests":
            continue
        body.append(heading + "\n\n" + text.strip("\n") + "\n")
    rest = linkify("\n".join(body), args.repo, args.reviewed)
    return "\n".join(head) + "\n" + rest.rstrip("\n") + "\n"


def _impact(f: Finding) -> str:
    text = f.fields.get("Impact line") or f.fields.get("Impact", "")
    text = " ".join(text.split())
    return text if len(text) <= IMPACT_CAP else text[:IMPACT_CAP - 1] + "…"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def resolve(f: Finding, hunks):
    """The location for the inline comment, and the finding's other locations."""
    locs = _locations(f)
    for loc in locs:
        if in_hunk(hunks, loc[0], loc[1]):
            return loc, [x for x in locs if x != loc]
    return None, locs


def build_summary(r: Review, args, hunks, file_url) -> str:
    critics = _critics(args)
    kind = "Light review" if args.mode == "light" else "Adversarial review"
    since = f", commits since `{args.since[:7]}`" if args.since else ""
    counts = " / ".join(f"{r.counts[k]} {WORDS[k]}" for k in LETTERS)
    top = [f"**{kind}, round {args.round}** of #{args.pr} at reviewed head "
           f"`{args.reviewed[:7]}`{since} ({MODE_LABEL[args.mode]}) · **{r.verdict}** · {counts}",
           f"{_critics_line(args, critics)} CI: {args.ci.rstrip('.')}."]
    top += _notes(args)
    if args.mode == "light":
        top.append(f"Done when: unchanged from round {args.round - 1}.")
    elif not r.items:
        top.append("Done when: no items.")
    else:
        met = sum(1 for _, s in r.items if s == "met")
        top.append(f"Done when: {met} of {len(r.items)} met.")
        top += [f"- {code_span(item)}: {state}" for item, state in r.items if state != "met"]
    tree = _map(r, args, hunks, full=False)
    top += ["", f"<details><summary>{tree.splitlines()[0]}</summary>", "",
            "```txt", tree, "```", "", "</details>", ""]

    default_critics = ", ".join(n for n, _ in critics)
    if args.notion.startswith("https://"):
        notion = f"Notion: [Work-in-progress notes, Reviews]({args.notion})"
    else:
        notion = NOTION_STATES[args.notion]
    links = notion if not file_url else (
        f"Full review: [{_file_path(args)}]({file_url}) · {notion}")
    where = ", in the review file" if file_url else ""

    def render(shown: str) -> str:
        rows = []
        for f in r.findings:
            if f.letter not in shown:
                continue
            fid = f"[{f.id}]({file_url}#{slug(f.heading)})" if file_url else f.id
            title = f.title
            if gets_inline_comment(f) and resolve(f, hunks)[0] is None:
                title += " (not on a changed line)"
            crit = f.fields.get("Critics") or default_critics
            rows.append(f"| {fid} | {_cell(title)} | {_cell(_impact(f))} | {_cell(crit)} |")
        out = list(top)
        if rows:
            out += ["| ID | Finding | Impact | Critics |", "|---|---|---|---|"] + rows
        else:
            out.append("No findings above NIT.")
        hidden = [k for k in "MLN" if k not in shown and r.counts[k]]
        names = {"M": "MEDIUM", "L": "LOW", "N": "NIT"}
        if hidden:
            out.append("")
            out += [f"{names[k]}: {r.counts[k]}{where}." for k in hidden]
        out += ["", links, "", f"<!-- ttl:{args.pr}-R{args.round}-summary -->"]
        return "\n".join(out) + "\n"

    text = render("BHML")
    if len(text) > SUMMARY_CAP:
        text = render("BHM")
    if len(text) > SUMMARY_CAP:
        text = render("BH")
    return text


# An inline comment is a pointer to the finding, not its full account: short by construction.
# Only B, H and M findings get one; L and N findings are in the summary's counts and the
# review file, so they don't fill the PR's conversation.
INLINE_SEVERITIES = "BHM"
ALSO_AT_SHOWN = 5


def gets_inline_comment(f: "Finding") -> bool:
    """A new B, H or M finding; or one raised from L or N, whose earlier version had no thread."""
    if f.letter not in INLINE_SEVERITIES:
        return False
    return f.earlier is None or f.earlier.split("-")[1][0] not in INLINE_SEVERITIES
FIX_WORDS = 40


def build_comments(r: Review, args, hunks, file_url) -> "list[dict]":
    critics = ", ".join(n for n, _ in _critics(args))
    comments = []
    for f in r.findings:
        if not gets_inline_comment(f):
            continue
        loc, others = resolve(f, hunks)
        if loc is None:
            continue
        body = [f"<!-- ttl:{args.pr}-{f.id} -->",
                f"**{f.id}** · {f.fields.get('Critics') or critics}", "",
                f"**{f.title}**", "", _impact(f)]
        if others:
            shown = ", ".join(code_span(o[2]) for o in others[:ALSO_AT_SHOWN])
            more = len(others) - ALSO_AT_SHOWN
            body += ["", "Also at: " + shown + (f", and {more} more" if more > 0 else "")]
        if file_url:
            body += ["", f"[Full finding in the review file]({file_url}#{slug(f.heading)})"]
        else:
            words = f.fields.get("Remediation", "").split()
            fix = " ".join(words[:FIX_WORDS]) + (" …" if len(words) > FIX_WORDS else "")
            body += ["", f"Suggested fix: {fix}"]
        comments.append({"path": loc[0], "line": loc[1], "side": "RIGHT",
                         "body": "\n".join(body) + "\n"})
    return comments


def build_replies(r: Review, args) -> "dict[str, str]":
    with open(args.prev, encoding="utf-8") as fh:
        earlier = re.findall(r"^### (R\d+-[BHMLN]\d+) · ", fh.read(), re.M)
    fixed: "dict[str, str]" = {}
    if args.fixed:
        with open(args.fixed, encoding="utf-8") as fh:
            for line in fh.read().splitlines():
                parts = line.split()
                if len(parts) >= 2:
                    fixed[parts[0]] = parts[1]
                elif parts:
                    raise BadInput(f"--fixed needs ID<TAB>commit, got {line!r}")
    relisted = {f.earlier: f.id for f in r.findings if f.earlier}
    replies = {}
    for eid in earlier:
        if eid.split("-")[1][0] not in INLINE_SEVERITIES:
            continue  # an earlier L or N finding has no thread worth a reply
        if eid in relisted:
            first = f"Still open as {relisted[eid]} at `{args.reviewed[:7]}`."
        elif eid in fixed:
            first = f"Fixed in `{fixed[eid]}`."
        else:
            first = f"Not repeated in round {args.round}."
        replies[eid] = f"{first}\n\n<!-- ttl:{args.pr}-R{args.round}-re-{eid} -->\n"
    return replies


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BadInput(message)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="build_review.py", description=__doc__,
                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="stage", parser_class=_Parser)
    stages = {"file": sub.add_parser("file"), "post": sub.add_parser("post")}
    for s in stages.values():
        s.add_argument("--reconciled", required=True)
        s.add_argument("--pr", type=int, required=True)
        s.add_argument("--repo", required=True)
        s.add_argument("--round", type=int, required=True)
        s.add_argument("--mode", choices=sorted(MODE_LABEL), required=True)
        s.add_argument("--reviewed", required=True)
        s.add_argument("--critic", action="append", default=[], required=True)
        s.add_argument("--ci", required=True)
        s.add_argument("--numstat", required=True)
        s.add_argument("--diff", required=True)
        s.add_argument("--notes")
        s.add_argument("--since")
    stages["file"].add_argument("--out", required=True)
    post = stages["post"]
    post.add_argument("--summary", required=True)
    post.add_argument("--review", required=True)
    target = post.add_mutually_exclusive_group(required=True)
    target.add_argument("--file-commit")
    target.add_argument("--no-review-file", action="store_true")
    post.add_argument("--notion", required=True)
    post.add_argument("--prev")
    post.add_argument("--fixed")
    post.add_argument("--replies")
    return p


def _write(path: str, text: str) -> None:
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def main(argv: "list[str] | None" = None) -> int:
    try:
        args = _parser().parse_args(argv)
        if args.stage is None:
            raise BadInput("name a stage: file or post")
        if not re.fullmatch(r"[0-9a-f]{7,40}", args.reviewed):
            raise BadInput(f"--reviewed must be a commit SHA, got {args.reviewed!r}")
        if args.round < 1:
            raise BadInput("--round must be >= 1")
        with open(args.reconciled, encoding="utf-8") as fh:
            r = parse_review(fh.read())
        validate(r, args.round, args.mode)
        with open(args.diff, encoding="utf-8") as fh:
            hunks = parse_hunks(fh.read())
        if args.stage == "file":
            _write(args.out, build_file(r, args, hunks))
            return 0
        if not (args.notion.startswith("https://") or args.notion in NOTION_STATES):
            raise BadInput("--notion must be a URL, unavailable, not-linked or pending")
        if (args.prev is None) != (args.replies is None):
            raise BadInput("--prev and --replies go together")
        file_url = None
        if args.file_commit:
            if not re.fullmatch(r"[0-9a-f]{7,40}", args.file_commit):
                raise BadInput(f"--file-commit must be a commit SHA, got {args.file_commit!r}")
            file_url = (f"https://github.com/{args.repo}/blob/{args.file_commit}/"
                        f"{_file_path(args)}")
        summary = build_summary(r, args, hunks, file_url)
        review = {"commit_id": args.reviewed, "event": "COMMENT", "body": summary,
                  "comments": build_comments(r, args, hunks, file_url)}
        replies = build_replies(r, args) if args.prev else {}
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except (OSError, ValueError) as e:
        print(f"build_review: {e}", file=sys.stderr)
        return 2
    _write(args.summary, summary)
    _write(args.review, json.dumps(review, indent=2, ensure_ascii=False) + "\n")
    for eid, text in replies.items():
        _write(os.path.join(args.replies, f"{eid}.md"), text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
