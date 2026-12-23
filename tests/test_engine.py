"""Engine-level tests for Crosswire Arena (rules, sim, renderer primitives)."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from crosswire import rules as rules_mod  # noqa: E402
from crosswire.sim import (  # noqa: E402
    alive_overlap,
    blink_path_clear,
    canonical_json,
    initial_state,
    input_text,
    make_input,
    normalize_input,
    player_of,
    rules_hash,
    sha256_json,
    start_state,
    state_hash,
    step,
    storm_margin,
)

V1 = "0.1.0"
V2 = "0.2.0"


def inp(p1=None, p2=None):
    return {"1": normalize_input(p1 or {}), "2": normalize_input(p2 or {})}


def make_state(rules, p1, p2):
    state = initial_state(rules)
    for slot, spec in ((1, p1), (2, p2)):
        player = player_of(state, slot)
        for key in ("x", "y", "dir", "score", "blink", "alive"):
            if key in spec:
                player[key] = spec[key]
        state["trails"][str(slot)] = [list(cell) for cell in spec["trail"]]
    return state


def rules_of(version):
    return copy.deepcopy(rules_mod.RULESETS[version])


class ProfileTests(unittest.TestCase):
    def test_profiles_and_default(self):
        self.assertEqual(rules_mod.DEFAULT_VERSION, "0.2.0")
        self.assertEqual(sorted(rules_mod.RULESETS), ["0.1.0", "0.2.0"])
        old = rules_mod.RULESETS["0.1.0"]
        new = rules_mod.RULESETS["0.2.0"]
        self.assertFalse(old["head_on_same_cell_is_lethal"])
        self.assertFalse(old["blink_requires_clear_path"])
        self.assertTrue(new["head_on_same_cell_is_lethal"])
        self.assertTrue(new["blink_requires_clear_path"])
        self.assertNotEqual(rules_hash(old), rules_hash(new))
        for key in ("grid", "walls", "spawns", "blink", "match", "storm", "tick_rate_hz", "frame_every_n_ticks"):
            self.assertEqual(old[key], new[key], key)
        self.assertEqual(new["storm"], {"start_tick": 30, "every_ticks": 25, "max_margin": 3})
        self.assertEqual(new["game"]["difficulty"], "hard")

    def test_initial_state(self):
        rules = rules_of(V2)
        state = initial_state(rules)
        self.assertEqual(state["tick"], 0)
        self.assertEqual(state["round"], 1)
        self.assertEqual(state["storm"], 0)
        self.assertFalse(state["finished"])
        self.assertIsNone(state["round_result"])
        p1, p2 = player_of(state, 1), player_of(state, 2)
        self.assertEqual((p1["x"], p1["y"], p1["dir"]), (4, 7, "R"))
        self.assertEqual((p2["x"], p2["y"], p2["dir"]), (20, 7, "L"))
        self.assertEqual(state["trails"], {"1": [[4, 7]], "2": [[20, 7]]})
        self.assertEqual(p1["blink"], 1)
        self.assertEqual(p1["score"], 0)
        self.assertEqual(state_hash(state), sha256_json(state))
        self.assertEqual(state_hash(copy.deepcopy(state)), state_hash(state))
        # insertion order must not change the hash
        reordered = {k: state[k] for k in reversed(list(state.keys()))}
        self.assertEqual(state_hash(reordered), state_hash(state))

    def test_rules_hash_is_canonical(self):
        rules = rules_of(V2)
        self.assertEqual(rules_hash(rules), rules_hash(copy.deepcopy(rules)))
        self.assertIn('"difficulty":"hard"', canonical_json(rules))


class MovementTests(unittest.TestCase):
    def test_straight_and_turn(self):
        rules = rules_of(V2)
        state = initial_state(rules)
        s1, events = step(state, inp(), rules)
        self.assertEqual(events, [])
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertEqual((p1["x"], p1["y"], p1["dir"]), (5, 7, "R"))
        self.assertEqual((p2["x"], p2["y"], p2["dir"]), (19, 7, "L"))
        self.assertEqual(s1["trails"]["1"], [[4, 7], [5, 7]])
        s2, _ = step(s1, inp({"left": True}, {"right": True}), rules)
        p1, p2 = player_of(s2, 1), player_of(s2, 2)
        self.assertEqual((p1["x"], p1["y"], p1["dir"]), (5, 6, "U"))
        self.assertEqual((p2["x"], p2["y"], p2["dir"]), (19, 6, "U"))
        self.assertEqual(s2["tick"], 2)

    def test_both_turn_keys_cancel(self):
        rules = rules_of(V2)
        s1, _ = step(initial_state(rules), inp({"left": True, "right": True}, {"left": True, "right": True}), rules)
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertEqual((p1["x"], p1["y"], p1["dir"]), (5, 7, "R"))
        self.assertEqual((p2["x"], p2["y"], p2["dir"]), (19, 7, "L"))

    def test_input_text(self):
        self.assertEqual(input_text(normalize_input({})), "-")
        self.assertEqual(input_text(normalize_input({"left": True})), "L")
        self.assertEqual(input_text(normalize_input({"right": True})), "R")
        self.assertEqual(input_text(normalize_input({"blink": True})), "B")
        self.assertEqual(input_text(normalize_input({"left": True, "blink": True})), "LB")
        self.assertEqual(input_text(normalize_input({"right": True, "blink": True})), "RB")
        self.assertEqual(input_text(normalize_input({"left": True, "right": True, "blink": True})), "LRB")
        self.assertEqual(input_text(make_input("straight", False)), "-")
        self.assertEqual(input_text(make_input("left", True)), "LB")


class CollisionTests(unittest.TestCase):
    def test_wall_death(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 5, "y": 3, "dir": "R", "trail": [[5, 3]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        s1, events = step(state, inp(), rules)
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertFalse(p1["alive"])
        self.assertTrue(p2["alive"])
        self.assertEqual((p2["x"], p2["y"]), (19, 7))
        self.assertEqual(p1["score"], 0)
        self.assertEqual(p2["score"], 1)
        self.assertEqual(s1["round_result"], "point")
        self.assertEqual(s1["round_winner"], 2)
        deaths = [e for e in events if e["type"] == "death"]
        self.assertEqual(deaths, [{"tick": 1, "type": "death", "slot": 1, "cause": "wall", "at": [6, 3]}])
        self.assertFalse(s1["finished"])

    def test_out_of_bounds_death(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 0, "y": 5, "dir": "L", "trail": [[0, 5]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        s1, events = step(state, inp(), rules)
        p1 = player_of(s1, 1)
        self.assertFalse(p1["alive"])
        self.assertEqual(p1["x"], -1)
        self.assertIn({"tick": 1, "type": "death", "slot": 1, "cause": "out_of_bounds", "at": [-1, 5]}, events)

    def test_trail_own_death(self):
        rules = rules_of(V2)
        state = make_state(
            rules,
            {"x": 5, "y": 5, "dir": "R", "trail": [[5, 5], [5, 4], [6, 4], [6, 5]]},
            {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]},
        )
        s1, events = step(state, inp(), rules)
        self.assertFalse(player_of(s1, 1)["alive"])
        self.assertIn("trail_own", [e["cause"] for e in events if e["type"] == "death"])

    def test_trail_other_death(self):
        rules = rules_of(V2)
        state = make_state(
            rules,
            {"x": 5, "y": 5, "dir": "R", "trail": [[5, 5]]},
            {"x": 10, "y": 4, "dir": "U", "trail": [[6, 5], [7, 5], [8, 5], [9, 5], [10, 5], [10, 4]]},
        )
        s1, events = step(state, inp(), rules)
        self.assertFalse(player_of(s1, 1)["alive"])
        self.assertTrue(player_of(s1, 2)["alive"])
        self.assertEqual((player_of(s1, 2)["x"], player_of(s1, 2)["y"]), (10, 3))
        self.assertIn("trail_other", [e["cause"] for e in events if e["type"] == "death"])

    def test_same_cell_head_on_v020_is_lethal(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 8, "y": 5, "dir": "R", "trail": [[8, 5]]}, {"x": 10, "y": 5, "dir": "L", "trail": [[10, 5]]})
        s1, events = step(state, inp(), rules)
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertFalse(p1["alive"])
        self.assertFalse(p2["alive"])
        self.assertEqual((p1["x"], p1["y"]), (9, 5))
        self.assertEqual((p2["x"], p2["y"]), (9, 5))
        self.assertIsNone(alive_overlap(s1))
        self.assertEqual(s1["round_result"], "draw")
        self.assertIsNone(s1["round_winner"])
        self.assertEqual({e["cause"] for e in events if e["type"] == "death"}, {"head_on"})
        self.assertEqual([e for e in events if e["type"] == "head_on"], [{"tick": 1, "type": "head_on", "at": [9, 5], "slots": [1, 2]}])
        self.assertNotIn([9, 5], s1["trails"]["1"])
        self.assertNotIn([9, 5], s1["trails"]["2"])
        self.assertEqual({p1["score"], p2["score"]}, {0})

    def test_same_cell_head_on_v010_is_bug(self):
        rules = rules_of(V1)
        state = make_state(rules, {"x": 8, "y": 5, "dir": "R", "trail": [[8, 5]]}, {"x": 10, "y": 5, "dir": "L", "trail": [[10, 5]]})
        s1, events = step(state, inp(), rules)
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertTrue(p1["alive"])
        self.assertTrue(p2["alive"])
        self.assertEqual((p1["x"], p1["y"]), (9, 5))
        self.assertEqual((p2["x"], p2["y"]), (9, 5))
        self.assertEqual(alive_overlap(s1), [9, 5])
        self.assertIsNone(s1["round_result"])
        self.assertFalse([e for e in events if e["type"] in ("death", "head_on")])
        self.assertIn([9, 5], s1["trails"]["1"])
        self.assertIn([9, 5], s1["trails"]["2"])

    def test_crossing_swap_is_lethal_in_both_versions(self):
        for version in (V1, V2):
            rules = rules_of(version)
            state = make_state(rules, {"x": 8, "y": 5, "dir": "R", "trail": [[8, 5]]}, {"x": 9, "y": 5, "dir": "L", "trail": [[9, 5]]})
            s1, events = step(state, inp(), rules)
            self.assertFalse(player_of(s1, 1)["alive"], version)
            self.assertFalse(player_of(s1, 2)["alive"], version)
            self.assertEqual(s1["round_result"], "draw", version)
            self.assertEqual({e["cause"] for e in events if e["type"] == "death"}, {"trail_other"}, version)


class StormTests(unittest.TestCase):
    def test_storm_margin_schedule(self):
        rules = rules_of(V2)
        self.assertEqual(storm_margin(0, rules), 0)
        self.assertEqual(storm_margin(29, rules), 0)
        self.assertEqual(storm_margin(30, rules), 1)
        self.assertEqual(storm_margin(54, rules), 1)
        self.assertEqual(storm_margin(55, rules), 2)
        self.assertEqual(storm_margin(80, rules), 3)
        self.assertEqual(storm_margin(500, rules), 3)

    def test_storm_kills_player_on_the_new_ring(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 0, "y": 5, "dir": "U", "trail": [[0, 5]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        state["round_tick"] = 29
        s1, events = step(state, inp(), rules)
        p1 = player_of(s1, 1)
        self.assertFalse(p1["alive"])
        self.assertEqual((p1["x"], p1["y"]), (0, 4))
        self.assertEqual(s1["storm"], 1)
        self.assertEqual(s1["round_tick"], 30)
        self.assertIn({"tick": 1, "type": "storm", "margin": 1, "safe": [1, 1, 23, 13]}, events)
        self.assertIn("storm", [e["cause"] for e in events if e["type"] == "death"])
        self.assertEqual(s1["round_result"], "point")
        self.assertEqual(s1["round_winner"], 2)


class BlinkTests(unittest.TestCase):
    def test_blink_success_moves_three_cells(self):
        rules = rules_of(V2)
        state = initial_state(rules)
        s1, events = step(state, inp({"blink": True}, {}), rules)
        p1, p2 = player_of(s1, 1), player_of(s1, 2)
        self.assertEqual((p1["x"], p1["y"]), (7, 7))
        self.assertEqual(p1["blink"], 0)
        self.assertTrue(p1["alive"])
        self.assertEqual((p2["x"], p2["y"]), (19, 7))
        blinks = [e for e in events if e["type"] == "blink"]
        self.assertEqual(
            blinks,
            [{"tick": 1, "type": "blink", "slot": 1, "from": [4, 7], "dir": "R", "path": [[5, 7], [6, 7], [7, 7]], "to": [7, 7]}],
        )
        self.assertEqual(s1["trails"]["1"], [[4, 7], [7, 7]])

    def test_blink_through_wall_rejected_in_v020(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 6, "y": 2, "dir": "D", "trail": [[6, 2]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        s1, events = step(state, inp({"blink": True}, {}), rules)
        p1 = player_of(s1, 1)
        self.assertEqual((p1["x"], p1["y"]), (6, 3))
        self.assertFalse(p1["alive"])
        self.assertEqual(p1["blink"], 1)
        self.assertFalse([e for e in events if e["type"] == "blink"])
        self.assertEqual([e["cause"] for e in events if e["type"] == "death"], ["wall"])

    def test_blink_through_wall_allowed_in_v010_bug(self):
        rules = rules_of(V1)
        state = make_state(rules, {"x": 6, "y": 2, "dir": "D", "trail": [[6, 2]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        s1, events = step(state, inp({"blink": True}, {}), rules)
        p1 = player_of(s1, 1)
        self.assertEqual((p1["x"], p1["y"]), (6, 5))
        self.assertTrue(p1["alive"])
        self.assertEqual(p1["blink"], 0)
        blinks = [e for e in events if e["type"] == "blink"]
        self.assertEqual(len(blinks), 1)
        self.assertEqual(blinks[0]["path"], [[6, 3], [6, 4], [6, 5]])
        self.assertFalse(blink_path_clear(state, blinks[0]["path"], rules))
        self.assertEqual(s1["round_result"], None)

    def test_blocked_landing_keeps_charge_and_moves_normally(self):
        rules = rules_of(V2)
        state = make_state(
            rules,
            {"x": 4, "y": 7, "dir": "R", "trail": [[4, 7]]},
            {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7], [7, 7]]},
        )
        s1, events = step(state, inp({"blink": True}, {}), rules)
        p1 = player_of(s1, 1)
        self.assertEqual((p1["x"], p1["y"]), (5, 7))
        self.assertTrue(p1["alive"])
        self.assertEqual(p1["blink"], 1)
        self.assertFalse([e for e in events if e["type"] == "blink"])

    def test_blink_landing_on_opponent_trail_is_rejected(self):
        rules = rules_of(V2)
        state = make_state(
            rules,
            {"x": 4, "y": 7, "dir": "R", "trail": [[4, 7]]},
            {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7], [7, 7]]},
        )
        s1, _ = step(state, inp({"blink": True}, {}), rules)
        self.assertEqual((player_of(s1, 1)["x"], player_of(s1, 1)["y"]), (5, 7))


class RoundAndMatchTests(unittest.TestCase):
    def test_round_reset_after_point(self):
        rules = rules_of(V2)
        state = make_state(rules, {"x": 5, "y": 3, "dir": "R", "trail": [[5, 3]]}, {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]]})
        s1, _ = step(state, inp(), rules)
        self.assertEqual(s1["round_result"], "point")
        self.assertFalse(player_of(s1, 1)["alive"])
        preview = start_state(s1, rules)
        self.assertEqual(preview["round"], 2)
        self.assertTrue(player_of(preview, 1)["alive"])
        self.assertEqual(state["round"], 1)  # preview must not mutate the input state
        s2, events = step(s1, inp(), rules)
        self.assertEqual(s2["round"], 2)
        self.assertEqual(s2["tick"], 2)
        self.assertEqual(s2["round_tick"], 1)
        self.assertIsNone(s2["round_result"])
        self.assertEqual(player_of(s2, 1)["score"], 0)
        self.assertEqual(player_of(s2, 2)["score"], 1)
        p1, p2 = player_of(s2, 1), player_of(s2, 2)
        self.assertEqual((p1["x"], p1["y"], p1["alive"], p1["blink"]), (5, 7, True, 1))
        self.assertEqual((p2["x"], p2["y"], p2["alive"]), (19, 7, True))
        self.assertEqual(s2["trails"]["1"], [[4, 7], [5, 7]])
        self.assertEqual(s2["trails"]["2"], [[20, 7], [19, 7]])
        self.assertIn({"tick": 2, "type": "round_start", "round": 2}, events)

    def test_points_win_ends_match(self):
        rules = rules_of(V2)
        state = make_state(
            rules,
            {"x": 5, "y": 3, "dir": "R", "trail": [[5, 3]]},
            {"x": 20, "y": 7, "dir": "L", "trail": [[20, 7]], "score": 2},
        )
        s1, events = step(state, inp(), rules)
        self.assertTrue(s1["finished"])
        self.assertEqual(s1["winner"], 2)
        self.assertEqual(s1["end_reason"], "points")
        self.assertEqual(player_of(s1, 2)["score"], 3)
        self.assertEqual([e for e in events if e["type"] == "match_end"][0]["end_reason"], "points")
        state_after, events_after = step(s1, inp(), rules)
        self.assertEqual(state_after, s1)
        self.assertEqual(events_after, [])

    def test_round_timeout_draw(self):
        rules = rules_of(V2)
        rules["match"]["round_max_ticks"] = 3
        state = initial_state(rules)
        for _ in range(3):
            state, events = step(state, inp(), rules)
        self.assertEqual(state["tick"], 3)
        self.assertEqual(state["round_result"], "draw_timeout")
        self.assertIsNone(state["round_winner"])
        self.assertEqual({p["score"] for p in state["players"]}, {0})
        self.assertFalse(state["finished"])
        self.assertIn({"tick": 3, "type": "round_end", "round": 1, "result": "draw_timeout", "winner": None, "scores": {"1": 0, "2": 0}, "round_tick": 3}, events)
        state, _ = step(state, inp(), rules)
        self.assertEqual((state["round"], state["round_tick"]), (2, 1))

    def test_tick_cap(self):
        rules = rules_of(V2)
        rules["match"]["max_ticks"] = 4
        state = initial_state(rules)
        for _ in range(4):
            state, events = step(state, inp(), rules)
        self.assertTrue(state["finished"])
        self.assertEqual(state["end_reason"], "tick_cap")
        self.assertIsNone(state["winner"])
        self.assertEqual(state["tick"], 4)
        self.assertEqual(events[-1]["type"], "match_end")
        self.assertEqual(events[-1]["end_reason"], "tick_cap")

    def test_round_cap_can_end_in_draw(self):
        rules = rules_of(V2)
        rules["match"]["max_rounds"] = 1
        state = make_state(rules, {"x": 8, "y": 5, "dir": "R", "trail": [[8, 5]]}, {"x": 10, "y": 5, "dir": "L", "trail": [[10, 5]]})
        s1, _ = step(state, inp(), rules)
        self.assertTrue(s1["finished"])
        self.assertIsNone(s1["winner"])
        self.assertEqual(s1["end_reason"], "round_cap")
        self.assertEqual(s1["round_result"], "draw")


if __name__ == "__main__":
    unittest.main()
