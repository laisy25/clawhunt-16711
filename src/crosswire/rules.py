"""Crosswire Arena - rule profiles.

A profile is a complete, JSON-serialisable rules snapshot.  Trajectories embed
the snapshot they were recorded under, so a later change to the default
profile never re-interprets old recordings.
"""

RULESETS = {
    "0.1.0": {
        "version": "0.1.0",
        "ruleset": "crosswire-hard",
        "game": {
            "id": "crosswire-arena",
            "title": "Crosswire Arena",
            "difficulty": "hard",
        },
        "tick_rate_hz": 20,
        "frame_every_n_ticks": 4,
        "grid": {"width": 25, "height": 15},
        "walls": [[6, 3], [6, 11], [12, 6], [12, 7], [12, 8], [18, 3], [18, 11]],
        "spawns": [
            {"slot": 1, "x": 4, "y": 7, "dir": "R"},
            {"slot": 2, "x": 20, "y": 7, "dir": "L"},
        ],
        "turn": {
            "left": "counterclockwise",
            "right": "clockwise",
            "both": "no_turn",
        },
        "blink": {
            "cells": 3,
            "charges_per_round": 1,
            "invalid_request": "ignored_no_charge_spent",
        },
        "match": {
            "points_to_win": 3,
            "max_rounds": 12,
            "max_ticks": 1800,
            "round_max_ticks": 700,
        },
        "storm": {"start_tick": 30, "every_ticks": 25, "max_margin": 3},
        "death_causes": [
            "out_of_bounds",
            "wall",
            "trail_own",
            "trail_other",
            "storm",
            "head_on",
        ],
        "head_on_same_cell_is_lethal": False,
        "blink_requires_clear_path": False,
    },
    "0.2.0": {
        "version": "0.2.0",
        "ruleset": "crosswire-hard",
        "game": {
            "id": "crosswire-arena",
            "title": "Crosswire Arena",
            "difficulty": "hard",
        },
        "tick_rate_hz": 20,
        "frame_every_n_ticks": 4,
        "grid": {"width": 25, "height": 15},
        "walls": [[6, 3], [6, 11], [12, 6], [12, 7], [12, 8], [18, 3], [18, 11]],
        "spawns": [
            {"slot": 1, "x": 4, "y": 7, "dir": "R"},
            {"slot": 2, "x": 20, "y": 7, "dir": "L"},
        ],
        "turn": {
            "left": "counterclockwise",
            "right": "clockwise",
            "both": "no_turn",
        },
        "blink": {
            "cells": 3,
            "charges_per_round": 1,
            "invalid_request": "ignored_no_charge_spent",
        },
        "match": {
            "points_to_win": 3,
            "max_rounds": 12,
            "max_ticks": 1800,
            "round_max_ticks": 700,
        },
        "storm": {"start_tick": 30, "every_ticks": 25, "max_margin": 3},
        "death_causes": [
            "out_of_bounds",
            "wall",
            "trail_own",
            "trail_other",
            "storm",
            "head_on",
        ],
        "head_on_same_cell_is_lethal": True,
        "blink_requires_clear_path": True,
    },
}

DEFAULT_VERSION = "0.2.0"
