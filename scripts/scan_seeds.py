#!/usr/bin/env python
"""In-process seed scan (no network, no frames).

Runs the same bot logic and the same `step()` as the real pipeline, one seed
at a time, and reports match outcomes plus rule audit findings (head-on
overlaps, blink paths that cross blocked cells).  Used to pick seeds for the
recorded trajectories; its output is selection evidence, not a delivered
trajectory.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from crosswire import rules as rules_mod  # noqa: E402
from crosswire.bots import make_bot  # noqa: E402
from crosswire.sim import alive_overlap, blink_path_clear, initial_state, start_state, state_hash, step  # noqa: E402


def simulate(version, seed, strategies=("chaser", "chaser"), max_ticks=None, round_max_ticks=None, max_rounds=None):
    rules = copy.deepcopy(rules_mod.RULESETS[version])
    if max_ticks is not None:
        rules["match"]["max_ticks"] = max_ticks
    if round_max_ticks is not None:
        rules["match"]["round_max_ticks"] = round_max_ticks
    if max_rounds is not None:
        rules["match"]["max_rounds"] = max_rounds
    bots = {s: make_bot(strategies[s - 1], s, seed, rules) for s in (1, 2)}
    state = initial_state(rules)
    overlaps = []
    bad_blinks = []
    blinks = 0
    head_ons = 0
    storms = 0
    death_causes = {}
    started = time.monotonic()
    while not state["finished"]:
        inputs = {str(s): bots[s].choose(state) for s in (1, 2)}
        previous = start_state(state, rules)
        state, events = step(state, inputs, rules)
        for event in events:
            if event["type"] == "storm":
                storms += 1
            elif event["type"] == "blink":
                blinks += 1
                if not blink_path_clear(previous, event["path"], rules):
                    bad_blinks.append(
                        {
                            "tick": event["tick"],
                            "slot": event["slot"],
                            "from": event["from"],
                            "path": event["path"],
                            "to": event["to"],
                        }
                    )
            elif event["type"] == "head_on":
                head_ons += 1
            elif event["type"] == "death":
                death_causes[event["cause"]] = death_causes.get(event["cause"], 0) + 1
        overlap = alive_overlap(state)
        if overlap is not None:
            overlaps.append({"tick": state["tick"], "at": overlap})
    elapsed_ms = round((time.monotonic() - started) * 1000.0, 1)
    result = {
        "version": version,
        "seed": seed,
        "strategies": list(strategies),
        "ticks": state["tick"],
        "rounds": state["round"],
        "winner": state["winner"],
        "scores": {str(p["slot"]): p["score"] for p in state["players"]},
        "end_reason": state["end_reason"],
        "final_state_hash": state_hash(state),
        "blinks": blinks,
        "storms": storms,
        "head_on_events": head_ons,
        "death_causes": death_causes,
        "overlap_ticks": [o["tick"] for o in overlaps][:8],
        "overlap_count": len(overlaps),
        "bad_blink_count": len(bad_blinks),
        "bad_blinks": bad_blinks[:4],
        "sim_ms": elapsed_ms,
    }
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Scan Crosswire Arena seeds in-process")
    parser.add_argument("--game-version", default=rules_mod.DEFAULT_VERSION, choices=sorted(rules_mod.RULESETS))
    parser.add_argument("--seed-start", type=int, default=1)
    parser.add_argument("--seed-end", type=int, default=20)
    parser.add_argument("--jsonl-out", default=None)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    rows = []
    for seed in range(args.seed_start, args.seed_end + 1):
        row = simulate(args.game_version, seed)
        rows.append(row)
        if not args.quiet:
            print(
                "seed=%(seed)-4d ticks=%(ticks)-4d rounds=%(rounds)-2d winner=%(winner)s scores=%(scores)s "
                "end=%(end_reason)s blinks=%(blinks)d storms=%(storms)d overlaps=%(overlap_count)d bad_blinks=%(bad_blink_count)d "
                "sim_ms=%(sim_ms)s" % row,
                flush=True,
            )
    if args.jsonl_out:
        with open(args.jsonl_out, "w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
