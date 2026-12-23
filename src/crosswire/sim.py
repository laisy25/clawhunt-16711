"""Deterministic simulation for Crosswire Arena.

`step(state, inputs, rules)` is the only state transition.  It is a pure
function of (state, inputs, rules): the same three arguments always produce
byte-identical JSON state and the same events.  Wall-clock time never enters
the state.
"""

from __future__ import annotations

import copy
import hashlib
import json

DIRS = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
LEFT_OF = {"U": "L", "L": "D", "D": "R", "R": "U"}
RIGHT_OF = {"U": "R", "R": "D", "D": "L", "L": "U"}
OPPONENT = {1: 2, 2: 1}
EMPTY_INPUT = {"left": False, "right": False, "blink": False}


# --------------------------------------------------------------------------
# canonical serialisation and hashing
# --------------------------------------------------------------------------

def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(obj) -> str:
    return sha256_text(canonical_json(obj))


def rules_hash(rules) -> str:
    return sha256_json(rules)


def state_hash(state) -> str:
    return sha256_json(state)


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def normalize_input(raw) -> dict:
    raw = raw or {}
    return {
        "left": bool(raw.get("left", False)),
        "right": bool(raw.get("right", False)),
        "blink": bool(raw.get("blink", False)),
    }


def normalize_inputs(raw) -> dict:
    raw = raw or {}
    return {
        "1": normalize_input(raw.get("1")),
        "2": normalize_input(raw.get("2")),
    }


def input_text(inp) -> str:
    s = ("L" if inp["left"] else "") + ("R" if inp["right"] else "") + ("B" if inp["blink"] else "")
    return s or "-"


def make_input(turn: str, blink: bool) -> dict:
    return {
        "left": turn == "left",
        "right": turn == "right",
        "blink": bool(blink),
    }


def player_of(state, slot):
    for p in state["players"]:
        if p["slot"] == slot:
            return p
    raise KeyError(slot)


def storm_margin(round_tick: int, rules) -> int:
    st = rules["storm"]
    if round_tick < st["start_tick"]:
        return 0
    return min(st["max_margin"], 1 + (round_tick - st["start_tick"]) // st["every_ticks"])


def in_storm(x: int, y: int, margin: int, width: int, height: int) -> bool:
    return x < margin or y < margin or x >= width - margin or y >= height - margin


# --------------------------------------------------------------------------
# initial state / round reset
# --------------------------------------------------------------------------

def initial_state(rules) -> dict:
    players = []
    trails = {}
    for sp in rules["spawns"]:
        players.append(
            {
                "slot": sp["slot"],
                "x": sp["x"],
                "y": sp["y"],
                "dir": sp["dir"],
                "score": 0,
                "blink": rules["blink"]["charges_per_round"],
                "alive": True,
            }
        )
        trails[str(sp["slot"])] = [[sp["x"], sp["y"]]]
    players.sort(key=lambda p: p["slot"])
    return {
        "tick": 0,
        "round": 1,
        "round_tick": 0,
        "storm": 0,
        "players": players,
        "trails": trails,
        "round_result": None,
        "round_winner": None,
        "winner": None,
        "finished": False,
        "end_reason": None,
    }


def _reset_round(state, rules) -> None:
    """In-place reset of the round-scoped fields (state is already a copy)."""
    spawns = {sp["slot"]: sp for sp in rules["spawns"]}
    for p in state["players"]:
        sp = spawns[p["slot"]]
        p["x"] = sp["x"]
        p["y"] = sp["y"]
        p["dir"] = sp["dir"]
        p["blink"] = rules["blink"]["charges_per_round"]
        p["alive"] = True
        state["trails"][str(p["slot"])] = [[sp["x"], sp["y"]]]
    state["round"] += 1
    state["round_tick"] = 0
    state["storm"] = 0
    state["round_result"] = None
    state["round_winner"] = None


def start_state(state, rules) -> dict:
    """Copy of `state` with a pending round reset applied but no tick taken.

    If the previous tick ended a round, the next tick starts from fresh spawns.
    Bots use this view to plan the input they are about to send.
    """
    s = copy.deepcopy(state)
    if s["round_result"] is not None and not s["finished"]:
        _reset_round(s, rules)
    return s


# --------------------------------------------------------------------------
# the single transition function
# --------------------------------------------------------------------------

def step(state, inputs, rules):
    """Advance one tick.  Returns (new_state, events)."""
    s = copy.deepcopy(state)
    events = []
    inp = normalize_inputs(inputs)

    # A round that ended on the previous tick is replaced at the start of this
    # tick; the inputs of this tick already apply to the fresh round.
    if s["round_result"] is not None and not s["finished"]:
        _reset_round(s, rules)
        events.append({"tick": s["tick"] + 1, "type": "round_start", "round": s["round"]})
    if s["finished"]:
        return s, events

    s["tick"] += 1
    tick = s["tick"]
    s["round_tick"] += 1

    grid = rules["grid"]
    width, height = grid["width"], grid["height"]
    walls = {tuple(w) for w in rules["walls"]}
    players = {p["slot"]: p for p in s["players"]}
    trails = {slot: {tuple(c) for c in s["trails"][str(slot)]} for slot in (1, 2)}

    prev_margin = s["storm"]
    margin = storm_margin(s["round_tick"], rules)
    s["storm"] = margin
    if margin != prev_margin:
        events.append(
            {
                "tick": tick,
                "type": "storm",
                "margin": margin,
                "safe": [margin, margin, width - 1 - margin, height - 1 - margin],
            }
        )

    # 1) turns (both keys pressed -> no turn)
    dirs = {}
    for slot in (1, 2):
        p = players[slot]
        d = p["dir"]
        i = inp[str(slot)]
        if i["left"] and not i["right"]:
            d = LEFT_OF[d]
        elif i["right"] and not i["left"]:
            d = RIGHT_OF[d]
        dirs[slot] = d

    # 2) simultaneous movement / blink
    alive_before = {slot: players[slot]["alive"] for slot in (1, 2)}
    new_pos = {}
    blinked = {}
    new_charge = {}
    blink_paths = {}
    for slot in (1, 2):
        p = players[slot]
        if not alive_before[slot]:
            new_pos[slot] = (p["x"], p["y"])
            blinked[slot] = False
            new_charge[slot] = p["blink"]
            continue
        head = (p["x"], p["y"])
        dx, dy = DIRS[dirs[slot]]
        cells = rules["blink"]["cells"]
        path = [(head[0] + dx * k, head[1] + dy * k) for k in range(1, cells + 1)]
        do_blink = False
        if inp[str(slot)]["blink"] and p["blink"] > 0:
            checks = path if rules["blink_requires_clear_path"] else path[-1:]
            ok = True
            for cx, cy in checks:
                if not (0 <= cx < width and 0 <= cy < height):
                    ok = False
                    break
                if (cx, cy) in walls or (cx, cy) in trails[1] or (cx, cy) in trails[2]:
                    ok = False
                    break
                if in_storm(cx, cy, margin, width, height):
                    ok = False
                    break
            do_blink = ok
        if do_blink:
            new_pos[slot] = path[-1]
            blinked[slot] = True
            new_charge[slot] = p["blink"] - 1
            blink_paths[slot] = path
            events.append(
                {
                    "tick": tick,
                    "type": "blink",
                    "slot": slot,
                    "from": [head[0], head[1]],
                    "dir": dirs[slot],
                    "path": [[x, y] for x, y in path],
                    "to": [path[-1][0], path[-1][1]],
                }
            )
        else:
            new_pos[slot] = (head[0] + dx, head[1] + dy)
            blinked[slot] = False
            new_charge[slot] = p["blink"]

    # 3) collisions are resolved against the pre-move world
    dead = {1: False, 2: False}
    cause = {1: None, 2: None}
    for slot in (1, 2):
        if not alive_before[slot] or blinked[slot]:
            continue
        x, y = new_pos[slot]
        if not (0 <= x < width and 0 <= y < height):
            dead[slot], cause[slot] = True, "out_of_bounds"
        elif (x, y) in walls:
            dead[slot], cause[slot] = True, "wall"
        elif (x, y) in trails[slot]:
            dead[slot], cause[slot] = True, "trail_own"
        elif (x, y) in trails[OPPONENT[slot]]:
            dead[slot], cause[slot] = True, "trail_other"
        elif in_storm(x, y, margin, width, height):
            dead[slot], cause[slot] = True, "storm"

    if (
        rules["head_on_same_cell_is_lethal"]
        and alive_before[1]
        and alive_before[2]
        and new_pos[1] == new_pos[2]
    ):
        dead[1], dead[2] = True, True
        cause[1], cause[2] = "head_on", "head_on"
        events.append(
            {
                "tick": tick,
                "type": "head_on",
                "at": [new_pos[1][0], new_pos[1][1]],
                "slots": [1, 2],
            }
        )

    # 4) commit positions, charges and trails
    for slot in (1, 2):
        if not alive_before[slot]:
            continue
        p = players[slot]
        p["x"], p["y"] = new_pos[slot]
        p["dir"] = dirs[slot]
        p["blink"] = new_charge[slot]
        p["alive"] = not dead[slot]
        if dead[slot]:
            events.append(
                {"tick": tick, "type": "death", "slot": slot, "cause": cause[slot], "at": [p["x"], p["y"]]}
            )
        else:
            s["trails"][str(slot)].append([p["x"], p["y"]])

    # 5) round outcome
    if alive_before[1] and alive_before[2]:
        result, round_winner = None, None
        if dead[1] and dead[2]:
            result, round_winner = "draw", None
        elif dead[1]:
            result, round_winner = "point", 2
        elif dead[2]:
            result, round_winner = "point", 1
        elif s["round_tick"] >= rules["match"]["round_max_ticks"]:
            result, round_winner = "draw_timeout", None
        if result is not None:
            if round_winner is not None:
                players[round_winner]["score"] += 1
            s["round_result"] = result
            s["round_winner"] = round_winner
            events.append(
                {
                    "tick": tick,
                    "type": "round_end",
                    "round": s["round"],
                    "result": result,
                    "winner": round_winner,
                    "scores": {str(1): players[1]["score"], str(2): players[2]["score"]},
                    "round_tick": s["round_tick"],
                }
            )

    # 6) match outcome
    if s["round_result"] is not None or tick >= rules["match"]["max_ticks"]:
        scores = {1: players[1]["score"], 2: players[2]["score"]}
        end_reason, winner = None, None
        if s["round_result"] is not None and max(scores.values()) >= rules["match"]["points_to_win"]:
            end_reason = "points"
            winner = 1 if scores[1] > scores[2] else 2
        elif tick >= rules["match"]["max_ticks"]:
            end_reason = "tick_cap"
            winner = 1 if scores[1] > scores[2] else (2 if scores[2] > scores[1] else None)
        elif s["round_result"] is not None and s["round"] >= rules["match"]["max_rounds"]:
            end_reason = "round_cap"
            winner = 1 if scores[1] > scores[2] else (2 if scores[2] > scores[1] else None)
        if end_reason is not None:
            s["finished"] = True
            s["winner"] = winner
            s["end_reason"] = end_reason
            events.append(
                {
                    "tick": tick,
                    "type": "match_end",
                    "winner": winner,
                    "scores": {"1": scores[1], "2": scores[2]},
                    "end_reason": end_reason,
                    "rounds": s["round"],
                }
            )
    return s, events


# --------------------------------------------------------------------------
# derived facts used by UI, bots and verifiers
# --------------------------------------------------------------------------

def blink_path_clear(state_before, path, rules) -> bool:
    """True if every cell of `path` is free in the pre-move state."""
    grid = rules["grid"]
    width, height = grid["width"], grid["height"]
    walls = {tuple(w) for w in rules["walls"]}
    trails = {tuple(c) for slot in (1, 2) for c in state_before["trails"][str(slot)]}
    margin = state_before["storm"]
    for x, y in path:
        if not (0 <= x < width and 0 <= y < height):
            return False
        if (x, y) in walls or (x, y) in trails:
            return False
        if in_storm(x, y, margin, width, height):
            return False
    return True


def alive_overlap(state):
    """Cells occupied by both alive players (head-on overlap)."""
    a, b = player_of(state, 1), player_of(state, 2)
    if a["alive"] and b["alive"] and (a["x"], a["y"]) == (b["x"], b["y"]):
        return [a["x"], a["y"]]
    return None


def result_summary(state) -> dict:
    return {
        "winner": state["winner"],
        "scores": {str(p["slot"]): p["score"] for p in state["players"]},
        "rounds": state["round"],
        "end_reason": state["end_reason"],
        "finished": state["finished"],
        "final_state_hash": state_hash(state),
    }
