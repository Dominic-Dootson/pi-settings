#!/usr/bin/env python3
"""Check a post, a review file or a commit message before it goes to GitHub.

Usage: check_pr_post.py --kind file|summary|review|reply|disposition|commit|readback
         --file FILE --pr N --repo OWNER/NAME --round R [--reviewed SHA] [--diff FILE]
         [--allow-pr N]... [--no-review-file] [--posted FILE] [--worktree DIR --branch NAME]

--kind review checks the review JSON (body and inline comments); it needs --reviewed and --diff.
--kind readback compares --posted (the body read back with gh api) with --file.
A review-file link must point at a pushed commit: --worktree and --branch name where to
fetch and check, unless --no-review-file.
Exit 0 when the post may go, 1 when it must not (every reason on stderr), 2 on bad usage,
3 when it must not and every reason is one the reconciler can fix in its text (each such
reason is marked [reconciler]).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_review import in_hunk, parse_hunks  # noqa: E402

KINDS = ("file", "summary", "review", "reply", "disposition", "commit", "readback")
CAPS = {"summary": 10_000, "review": 10_000, "disposition": 6_000, "reply": 1_000}
SUBJECT_CAP = 100
INLINE_WORDS = 200
FIXABLE = "[reconciler] "
SUMMARY_HEADERS = ("**Adversarial review, round", "**Light review, round")
REPLY_HEADERS = ("Still open", "Fixed in", "Not repeated")
BANNED = re.compile(r"^\s{0,3}(?:#{1,6}\s+|\*\*)\s*(what remains|remaining|follow-ups?|"
                    r"next steps|repo-wide gaps)\b", re.I | re.M)
COUNT_WORDS = re.compile(r"\d+ blocking / \d+ high / \d+ medium / \d+ low / \d+ nit")
COUNTS_LINE = re.compile(r"^Counts: B \d+ / H \d+ / M \d+ / L \d+ / N \d+\s*$", re.M)
NOTION = re.compile(r"Notion: (?:\[[^\]]+\]\(https://[^)\s]+\)|unavailable|not linked|pending)")
PLACEHOLDER = re.compile(r"\{[A-Za-z][^{}\n]{0,60}\}")
OLD_REF = re.compile(r"[Rr]ound \d+,? #\d+")
BARE_NUMBER = re.compile(r"(?<!&)#(\d+)\b")
OLD_WORDS = re.compile(r"\b(MAJOR|MINOR)\b")


class Usage(ValueError):
    pass


def _without_fences(text: str) -> str:
    out, fence = [], None
    for line in text.split("\n"):
        stripped = line.lstrip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            fence = stripped[:3]
            continue
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
            continue
        out.append(line)
    return "\n".join(out)


def prose(text: str) -> str:
    """The text GitHub would render as prose: no code, HTML comments or URLs."""
    text = _without_fences(text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"(`+)(.+?)\1", "", text)
    return re.sub(r"https?://[^\s)>\]]+", "", text)


def content_errors(text: str, args) -> "list[str]":
    """Rules for any text that GitHub renders or links: placeholders, references, headings.

    Every one of these comes from the reconciled review's text, so each is marked FIXABLE.
    """
    return [FIXABLE + e for e in _content_errors(text, args)]


def _content_errors(text: str, args) -> "list[str]":
    errors = []
    p = prose(text)
    m = PLACEHOLDER.search(p)
    if m:
        errors.append(f"a placeholder is left: {m.group(0)}")
    m = BANNED.search(_without_fences(text))
    if m:
        errors.append(f"a banned heading: {m.group(0).strip()} (this post covers only this PR)")
    m = OLD_REF.search(p)
    if m:
        errors.append(f"an old finding reference: {m.group(0)!r}; cite findings as R{{r}}-{{S}}{{n}}")
    allowed = {args.pr, *args.allow_pr}
    for num in sorted({int(n) for n in BARE_NUMBER.findall(p)} - allowed):
        errors.append(f"#{num} links to PR or issue {num}; only #{args.pr} or a stacked PR "
                      "named with --allow-pr may appear outside a code span")
    for word in sorted(set(OLD_WORDS.findall(p))):
        errors.append(f"the old severity word {word}; use BLOCKING, HIGH, MEDIUM, LOW or NIT")
    return errors


def _git(args, *cmd) -> "subprocess.CompletedProcess":
    return subprocess.run(["git", "-C", args.worktree, *cmd], capture_output=True, text=True)


def link_errors(text: str, args, any_round: bool) -> "list[str]":
    if args.no_review_file:
        return []
    rnd = r"\d+" if any_round else str(args.round)
    link = re.compile(r"https://github\.com/" + re.escape(args.repo) + r"/blob/([0-9a-f]{7,40})/"
                      r"docs/reviews/pr-" + str(args.pr) + r"/round-" + rnd + r"\.md")
    commits = sorted(set(link.findall(text)))
    if not commits:
        where = "round-{n}.md" if any_round else f"round-{args.round}.md"
        return [f"the review-file link is missing: https://github.com/{args.repo}/blob/{{commit}}"
                f"/docs/reviews/pr-{args.pr}/{where}"]
    if not (args.worktree and args.branch):
        raise Usage("a review-file link is checked against the remote: pass --worktree and "
                    "--branch, or --no-review-file")
    fetch = _git(args, "fetch", "-q", "origin", args.branch)
    if fetch.returncode != 0:
        return [f"git fetch origin {args.branch} failed: {fetch.stderr.strip()}"]
    errors = []
    for sha in commits:
        r = _git(args, "merge-base", "--is-ancestor", sha, f"origin/{args.branch}")
        if r.returncode != 0:
            errors.append(f"the review-file link's commit {sha} is not pushed to "
                          f"origin/{args.branch}")
    return errors


def summary_errors(text: str, args) -> "list[str]":
    errors = []
    if not text.startswith(SUMMARY_HEADERS):
        errors.append("the first line must start with " + " or ".join(SUMMARY_HEADERS))
    if not COUNT_WORDS.search(text):
        errors.append("the counts are missing: {b} blocking / {h} high / {m} medium / {l} low "
                      "/ {n} nit")
    if not NOTION.search(text):
        errors.append("the Notion link is missing: a work-in-progress link, or Notion: "
                      "unavailable, not linked or pending")
    marker = f"<!-- ttl:{args.pr}-R{args.round}-summary -->"
    if marker not in text:
        errors.append(f"the summary lacks its marker {marker}")
    return errors + content_errors(text, args) + link_errors(text, args, any_round=False)


def review_errors(raw: str, args) -> "list[str]":
    if not args.reviewed or not args.diff:
        raise Usage("--kind review needs --reviewed and --diff")
    try:
        data = json.loads(raw)
    except ValueError as e:
        return [f"the review JSON is invalid: {e}"]
    if not isinstance(data, dict):
        return ["the review JSON is not an object"]
    errors = []
    if data.get("commit_id") != args.reviewed:
        errors.append(f"commit_id is {data.get('commit_id')!r}, not the reviewed head "
                      f"{args.reviewed}")
    if data.get("event") != "COMMENT":
        errors.append(f"event is {data.get('event')!r}, not COMMENT")
    body = data.get("body")
    if not isinstance(body, str) or not body.strip():
        errors.append("the review body is empty")
    else:
        errors += _cap(body, "review")
        errors += summary_errors(body, args)
    with open(args.diff, encoding="utf-8") as fh:
        hunks = parse_hunks(fh.read())
    marker = re.compile(r"<!-- ttl:" + str(args.pr) + r"-R" + str(args.round) +
                        r"-[BHMLN]\d+ -->")
    comments = data.get("comments", [])
    if not isinstance(comments, list):
        return errors + ["comments is not a list"]
    for i, c in enumerate(comments, 1):
        where = f"comment {i}"
        if not isinstance(c, dict):
            errors.append(f"{where} is not an object")
            continue
        text = c.get("body")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{where} is empty")
            continue
        if not marker.search(text):
            errors.append(f"{where} lacks its marker <!-- ttl:{args.pr}-R{args.round}-{{ID}} -->")
        if c.get("side") != "RIGHT":
            errors.append(f"{where} has side {c.get('side')!r}, not RIGHT")
        path, line = c.get("path"), c.get("line")
        if not isinstance(path, str) or not isinstance(line, int) or not in_hunk(hunks, path,
                                                                                 line):
            errors.append(f"{where} is on {path}:{line}, outside the diff's hunks")
        words = len(re.sub(r"<!--.*?-->", "", text, flags=re.S).split())
        if words > INLINE_WORDS:
            errors.append(f"{FIXABLE}{where} has {words} words, over the {INLINE_WORDS}-word cap "
                          "for an inline comment; shorten its title, impact line or remediation")
        errors += [f"{FIXABLE}{where}: {e[len(FIXABLE):]}" for e in content_errors(text, args)]
    return errors


def _cap(text: str, kind: str) -> "list[str]":
    cap = CAPS[kind]
    if len(text) > cap:
        return [f"{len(text)} characters, over the {kind} cap of {cap}"]
    return []


def _normalise(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(ln.rstrip() for ln in lines).strip("\n")


def errors_for(args) -> "list[str]":
    if args.kind == "readback":
        if not args.posted:
            raise Usage("--kind readback needs --posted")
    try:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        return [f"{args.file} is missing"]
    if not text.strip():
        return [f"{args.file} is empty"]
    if args.kind == "readback":
        with open(args.posted, encoding="utf-8") as fh:
            posted = fh.read()
        if _normalise(posted) != _normalise(text):
            return ["the posted body differs from the file it was posted from"]
        return []
    if args.kind == "review":
        return review_errors(text, args)
    if args.kind == "summary":
        return _cap(text, "summary") + summary_errors(text, args)
    errors = content_errors(text, args)
    first = text.split("\n", 1)[0]
    if args.kind == "file":
        header = f"# Review of #{args.pr}, round {args.round}"
        if first.rstrip() != header:
            errors.append(f"the first line must be {header}")
        if not COUNTS_LINE.search(text):
            errors.append("the counts line is missing: Counts: B n / H n / M n / L n / N n")
        if args.reviewed and f"Reviewed head: `{args.reviewed}`" not in text:
            errors.append(f"the Reviewed head: line doesn't name {args.reviewed}")
    elif args.kind == "reply":
        if not first.startswith(REPLY_HEADERS):
            errors.append("the first line must start with " + ", ".join(REPLY_HEADERS))
        marker = (r"<!-- ttl:" + str(args.pr) + r"-R" + str(args.round) +
                  r"-re-R\d+-[BHMLN]\d+ -->")
        if not re.search(marker, text):
            errors.append(f"the reply lacks its marker <!-- ttl:{args.pr}-R{args.round}-re-{{ID}} -->")
        errors += _cap(text, "reply")
    elif args.kind == "disposition":
        if not first.startswith("**Adversarial review stopped"):
            errors.append("the first line must start with **Adversarial review stopped")
        if not COUNT_WORDS.search(text):
            errors.append("the counts by round are missing: {b} blocking / {h} high / "
                          "{m} medium / {l} low / {n} nit")
        errors += _cap(text, "disposition")
        errors += link_errors(text, args, any_round=True)
    elif args.kind == "commit":
        if len(first) > SUBJECT_CAP:
            errors.append(f"the subject has {len(first)} characters, over the cap of "
                          f"{SUBJECT_CAP}")
    return errors


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(prog="check_pr_post.py", description=__doc__,
                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kind", choices=KINDS, required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--reviewed")
    p.add_argument("--diff")
    p.add_argument("--allow-pr", type=int, action="append", default=[])
    p.add_argument("--no-review-file", action="store_true")
    p.add_argument("--posted")
    p.add_argument("--worktree")
    p.add_argument("--branch")
    try:
        args = p.parse_args(argv)
        errors = errors_for(args)
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except (Usage, OSError) as e:
        print(f"check_pr_post: {e}", file=sys.stderr)
        return 2
    for e in errors:
        print(f"check_pr_post: {e}", file=sys.stderr)
    if not errors:
        return 0
    return 3 if all(e.startswith(FIXABLE) for e in errors) else 1


if __name__ == "__main__":
    sys.exit(main())
