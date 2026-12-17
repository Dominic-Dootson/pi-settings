#!/usr/bin/env python3
"""Draw cross-family critics from the Pi/Radius model pool with a real random generator."""
from __future__ import annotations

import argparse
import json
import random
import secrets
import sys
from typing import Iterable

CONFIG = {
    "families": {
        "Anthropic": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"],
        "OpenAI": ["gpt-6.3-astra", "gpt-6.2-sol"],
        "Google": ["gemini-4-neon"],
        "Moonshot": ["kimi-k3.1-pro"],
        "xAI": ["grok-4.7"],
        "Zhipu": ["glm-5.4"],
        "Mistral": ["mistral-large-4"],
    },
}


class Exhausted(Exception):
    """No candidate is left after applying --exclude."""


def _model_to_family() -> dict[str, str]:
    return {
        model: family
        for family, models in CONFIG["families"].items()
        for model in models
    }


def _available(excl: set[str], *, exclude_families: set[str] = frozenset()) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for family, models in CONFIG["families"].items():
        if family in exclude_families:
            continue
        remaining = [m for m in models if m not in excl]
        if remaining:
            out[family] = remaining
    return out


def _pick_from(pool: dict[str, list[str]], rng: random.Random) -> dict[str, str]:
    family = rng.choice(list(pool.keys()))
    model = rng.choice(pool[family])
    return {"model": model, "family": family}


def draw(
    round_no: int,
    *,
    exclude: Iterable[str] = (),
    rng: random.Random,
) -> list[dict[str, str]]:
    if round_no < 1:
        raise ValueError("round must be >= 1")
    pool = _available(set(exclude))
    if len(pool) < 2:
        raise Exhausted("fewer than two model families left after --exclude")
    families = rng.sample(list(pool.keys()), 2)
    critics = [{"model": rng.choice(pool[f]), "family": f} for f in families]
    rng.shuffle(critics)
    return critics


def single(*, exclude: Iterable[str] = (), rng: random.Random) -> dict[str, str]:
    pool = _available(set(exclude))
    if not pool:
        raise Exhausted("no critic left after --exclude")
    return _pick_from(pool, rng)


def substitute(*, exclude: Iterable[str] = (), rng: random.Random) -> dict[str, str]:
    excl = set(exclude)
    m2f = _model_to_family()
    used_families = {m2f[m] for m in excl if m in m2f}
    # Prefer a family not already used in this round; fall back to any remaining model.
    pool = _available(excl, exclude_families=used_families) or _available(excl)
    if not pool:
        raise Exhausted("no substitute critic left after --exclude")
    return _pick_from(pool, rng)


def escalate(*, exclude: Iterable[str] = (), rng: random.Random) -> dict[str, str]:
    excl = set(exclude)
    m2f = _model_to_family()
    used_families = {m2f[m] for m in excl if m in m2f}
    pool = _available(excl, exclude_families=used_families)
    if not pool:
        raise Exhausted("cannot escalate: every model family is excluded")
    return _pick_from(pool, rng)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(prog="pick_critics.py", description=__doc__)
    p.add_argument("--round", type=int, required=True, dest="round_no")
    p.add_argument("--exclude", action="append", default=[], metavar="MODEL")
    p.add_argument("--seed", type=int)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--single", action="store_true")
    g.add_argument("--substitute", action="store_true")
    g.add_argument("--escalate", action="store_true")
    try:
        args = p.parse_args(argv)
        if args.round_no < 1:
            raise ValueError("--round must be >= 1")
        known = list(_model_to_family().keys())
        unknown = [m for m in args.exclude if m not in known]
        if unknown:
            raise ValueError(
                f"unknown --exclude model(s): {', '.join(unknown)}; "
                f"valid ids: {', '.join(known)}"
            )
        rng = random.Random(args.seed) if args.seed is not None else secrets.SystemRandom()
        if args.single:
            critics = [single(exclude=args.exclude, rng=rng)]
        elif args.substitute:
            critics = [substitute(exclude=args.exclude, rng=rng)]
        elif args.escalate:
            critics = [escalate(exclude=args.exclude, rng=rng)]
        else:
            critics = draw(args.round_no, exclude=args.exclude, rng=rng)
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except (ValueError, Exhausted) as e:
        print(f"pick_critics: {e}", file=sys.stderr)
        return 2
    print(json.dumps({"critics": critics}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
