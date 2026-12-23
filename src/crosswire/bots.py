"""Deterministic bot clients for Crosswire Arena.

Two strategies live here:

* ``chaser`` - the delivered "hard" opponent: closes distance to the opponent
  while requiring survival against all three turn choices of the opponent for
  the next tick and one more tick of lookahead.  Ties are broken with a
  per-bot xorshift32 stream seeded from (match seed, slot), so two bots never
  share a decision stream and never depend on wall-clock time.
* ``straight`` - never turns and never blinks; only used by tests.

Bot outputs are ordinary protocol inputs.  Recorded trajectories store the
inputs that were actually applied, so verification never needs to re-run a bot.
"""

from __future__ import annotations

from collections import deque

from .sim import (
    DIRS,
    EMPTY_INPUT,
    OPPONENT,
    make_input,
    player_of,
    start_state,
    step,
)

TURN_CHOICES = ("straight", "left", "right")


def _seed_rng(value: int) -> int:
    value &= 0xFFFFFFFF
    return value or 0x9E3779B9


def _xorshift32(value: int) -> int:
    value ^= (value << 13) & 0xFFFFFFFF
    value ^= value >> 17
    value ^= (value << 5) & 0xFFFFFFFF
    return value & 0xFFFFFFFF


class ChaserBot:
    def __init__(self, slot: int, seed: int, rules):
        self.slot = slot
        self.opp = OPPONENT[slot]
        self.rules = rules
        self.rng = _seed_rng((int(seed) & 0xFFFFFFFF) ^ (0x9E3779B9 * slot))

    def _rand(self) -> int:
        self.rng = _xorshift32(self.rng)
        return self.rng

    def _distance(self, state) -> int:
        me = player_of(state, self.slot)
        opp = player_of(state, self.opp)
        grid = self.rules["grid"]
        width, height = grid["width"], grid["height"]
        walls = {tuple(w) for w in self.rules["walls"]}
        trails = {tuple(c) for slot in (1, 2) for c in state["trails"][str(slot)]}
        margin = state["storm"]
        goal = (opp["x"], opp["y"])
        start = (me["x"], me["y"])

        def blocked(x, y):
            if not (0 <= x < width and 0 <= y < height):
                return True
            if (x, y) in walls:
                return True
            if (x, y) != goal and (x, y) in trails:
                return True
            if x < margin or y < margin or x >= width - margin or y >= height - margin:
                return True
            return False

        if start == goal:
            return 0
        seen = {start}
        queue = deque([(start[0], start[1], 0)])
        while queue:
            x, y, d = queue.popleft()
            for dx, dy in DIRS.values():
                nx, ny = x + dx, y + dy
                if (nx, ny) in seen or blocked(nx, ny):
                    continue
                if (nx, ny) == goal:
                    return d + 1
                seen.add((nx, ny))
                queue.append((nx, ny, d + 1))
        return 999

    def choose(self, state) -> dict:
        s0 = start_state(state, self.rules)
        me = player_of(s0, self.slot)
        if s0["finished"] or not me["alive"]:
            return dict(EMPTY_INPUT)

        actions = [(turn, False) for turn in TURN_CHOICES]
        if me["blink"] > 0:
            actions += [(turn, True) for turn in TURN_CHOICES]

        scored = []
        for turn, blink in actions:
            my_input = make_input(turn, blink)
            survived = 0
            lookahead = 0
            nearest = 999
            for opp_turn in TURN_CHOICES:
                inputs = {
                    str(self.slot): my_input,
                    str(self.opp): make_input(opp_turn, False),
                }
                s1, _ = step(s0, inputs, self.rules)
                me1 = player_of(s1, self.slot)
                if not me1["alive"]:
                    continue
                survived += 1
                if s1["finished"]:
                    lookahead += 1
                    nearest = min(nearest, self._distance(s1))
                    continue
                for next_turn in TURN_CHOICES:
                    follow = {
                        str(self.slot): make_input(next_turn, False),
                        str(self.opp): make_input("straight", False),
                    }
                    s2, _ = step(s1, follow, self.rules)
                    if player_of(s2, self.slot)["alive"]:
                        lookahead += 1
                        break
                nearest = min(nearest, self._distance(s1))
            scored.append(
                {
                    "input": my_input,
                    "survived": survived,
                    "lookahead": lookahead,
                    "nearest": nearest,
                    "blink": 1 if blink else 0,
                }
            )

        # Blink is a one-shot resource: charge a 4-cell distance penalty so a
        # blink is only chosen when it buys survival or a materially shorter
        # route, never as a free head start at the spawn.
        def key(entry):
            return (
                entry["survived"],
                entry["lookahead"],
                -(entry["nearest"] + (4 if entry["blink"] else 0)),
            )

        best_key = max(key(entry) for entry in scored)
        top = [entry for entry in scored if key(entry) == best_key]
        pick = top[self._rand() % len(top)]
        return dict(pick["input"])


class StraightBot:
    def __init__(self, slot: int, seed: int, rules):
        self.slot = slot

    def choose(self, state) -> dict:
        return dict(EMPTY_INPUT)


def make_bot(strategy: str, slot: int, seed: int, rules):
    if strategy == "chaser":
        return ChaserBot(slot, seed, rules)
    if strategy == "straight":
        return StraightBot(slot, seed, rules)
    raise ValueError("unknown bot strategy: %r" % (strategy,))
