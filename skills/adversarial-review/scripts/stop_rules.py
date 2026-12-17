#!/usr/bin/env python3
"""Decide whether the adversarial-review fix loop stops after a review round."""
from __future__ import annotations

import argparse
import json
import sys

CAP = 10


def decide(counts: list[int], mode: str, report_only_seen: bool = False) -> dict:
    """Return {"stop": bool, "reason": str} for the non-nit counts, one per round so far.

    Rules are checked in order; the first match wins.
    """
    if not counts:
        raise ValueError("counts must not be empty")
    c = counts
    n = len(c)
    if report_only_seen:
        return _result("report-only")
    if c[-1] == 0:
        return _result("nits")
    if mode.startswith("rounds:") and n >= int(mode.split(":", 1)[1]):
        return _result("rounds")
    if n >= 3 and c[-3] < c[-2] < c[-1]:
        return _result("diverging")
    if n >= 3 and min(c[-2:]) >= min(c[:-2]):
        return _result("no-progress")
    if n >= CAP:
        return _result("cap")
    return _result("continue")


def _result(reason: str) -> dict:
    return {"stop": reason != "continue", "reason": reason}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parse_counts(text: str) -> list[int]:
    parts = text.split(",")
    counts = []
    for part in parts:
        try:
            value = int(part)
        except ValueError:
            raise ValueError(f"counts must be comma-separated integers, got {part!r}")
        if value < 0:
            raise ValueError(f"counts must not be negative, got {value}")
        counts.append(value)
    if not counts:
        raise ValueError("counts must not be empty")
    return counts


def _parse_mode(mode: str) -> str:
    if mode == "until-nits":
        return mode
    if mode.startswith("rounds:"):
        try:
            n = int(mode.split(":", 1)[1])
        except ValueError:
            raise ValueError(f"rounds:N needs an integer N, got {mode!r}")
        if n < 1:
            raise ValueError(f"rounds:N needs N >= 1, got {n}")
        if n > CAP:
            raise ValueError(f"rounds:N needs N <= {CAP} (the hard cap), got {n}")
        return mode
    raise ValueError(f"mode must be until-nits or rounds:N, got {mode!r}")


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(prog="stop_rules.py", description=__doc__)
    p.add_argument("--counts", required=True)
    p.add_argument("--mode", required=True)
    p.add_argument("--report-only-seen", action="store_true")
    try:
        args = p.parse_args(argv)
        counts = _parse_counts(args.counts)
        mode = _parse_mode(args.mode)
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except ValueError as e:
        print(f"stop_rules: {e}", file=sys.stderr)
        return 2
    print(json.dumps(decide(counts, mode, args.report_only_seen)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
