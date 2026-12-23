"""Pipeline tests: bot regression, determinism, real cross-process recording and tamper detection."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "src"), str(ROOT / "scripts")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import record_match  # noqa: E402
from crosswire import rules as rules_mod  # noqa: E402
from crosswire.bots import make_bot  # noqa: E402
from crosswire.render import render_frame  # noqa: E402
from crosswire.sim import initial_state, step  # noqa: E402
from scan_seeds import simulate  # noqa: E402
from verify_trajectory import verify_trajectory  # noqa: E402


class RegressionTests(unittest.TestCase):
    def test_bug001_and_bug002_seed3_regression(self):
        old = simulate("0.1.0", 3)
        new = simulate("0.2.0", 3)
        # legacy rules: head-on entries leave both bots alive on the same cell,
        # and landing-only blink checks cross blocked cells
        self.assertEqual(old["overlap_ticks"][0], 11)
        self.assertEqual(old["overlap_count"], 124)
        self.assertEqual(old["bad_blink_count"], 9)
        self.assertEqual(old["scores"], {"1": 0, "2": 3})
        # fixed rules: same seed and bots, no overlap, no blocked blink path
        self.assertEqual(new["overlap_count"], 0)
        self.assertEqual(new["bad_blink_count"], 0)
        self.assertEqual(new["end_reason"], "points")
        self.assertEqual(new["ticks"], 305)
        self.assertEqual(new["scores"], {"1": 2, "2": 3})
        self.assertNotEqual(old["final_state_hash"], new["final_state_hash"])

    def test_full_matches_finish_by_points(self):
        for seed in (10, 15):
            row = simulate("0.2.0", seed)
            self.assertEqual(row["end_reason"], "points", seed)
            self.assertEqual(row["overlap_count"], 0, seed)
            self.assertEqual(row["bad_blink_count"], 0, seed)
            self.assertEqual(max(row["scores"].values()), 3, seed)
            self.assertGreaterEqual(row["storms"], 3, seed)

    def test_bot_determinism(self):
        first = simulate("0.2.0", 10, max_ticks=45)
        second = simulate("0.2.0", 10, max_ticks=45)
        first.pop("sim_ms")
        second.pop("sim_ms")
        self.assertEqual(first, second)

        rules = copy.deepcopy(rules_mod.RULESETS["0.2.0"])
        bots_a = {s: make_bot("chaser", s, 10, rules) for s in (1, 2)}
        bots_b = {s: make_bot("chaser", s, 10, rules) for s in (1, 2)}
        state_a, state_b = initial_state(rules), initial_state(rules)
        for _ in range(12):
            inputs_a = {str(s): bots_a[s].choose(state_a) for s in (1, 2)}
            inputs_b = {str(s): bots_b[s].choose(state_b) for s in (1, 2)}
            self.assertEqual(inputs_a, inputs_b)
            state_a, _ = step(state_a, inputs_a, rules)
            state_b, _ = step(state_b, inputs_b, rules)
        self.assertEqual(state_a, state_b)


class RenderDeterminismTests(unittest.TestCase):
    def test_render_initial_frame_is_deterministic(self):
        rules = copy.deepcopy(rules_mod.RULESETS["0.2.0"])
        state = initial_state(rules)
        meta = {
            "match_id": "render-test",
            "version": "0.2.0",
            "names": {"1": "ALPHA", "2": "BRAVO"},
            "rules_hash": "0" * 64,
            "renderer": "renderer-1",
        }
        empty = {"1": {"left": False, "right": False, "blink": False}, "2": {"left": False, "right": False, "blink": False}}
        img_a = render_frame(state, empty, meta, rules)
        img_b = render_frame(state, empty, meta, rules)
        self.assertEqual(img_a.size, (1128, 568))
        self.assertEqual(hashlib.sha256(img_a.convert("RGB").tobytes()).hexdigest(), hashlib.sha256(img_b.convert("RGB").tobytes()).hexdigest())


class EndToEndTests(unittest.TestCase):
    def test_real_match_records_and_verifies(self):
        with tempfile.TemporaryDirectory(prefix="crosswire-e2e-") as tmp:
            out_root = Path(tmp) / "trajectories"
            argv = [
                "--out-root",
                str(out_root),
                "--match-id",
                "e2e-smoke",
                "--seed",
                "5",
                "--game-version",
                "0.2.0",
                "--max-ticks",
                "28",
                "--bot1-name",
                "TEST-A",
                "--bot2-name",
                "TEST-B",
            ]
            with redirect_stdout(io.StringIO()) as buffer:
                code = record_match.main(argv)
            log = buffer.getvalue()
            self.assertEqual(code, 0, log[-2000:])
            self.assertIn("missed_inputs=0", log)

            outdir = out_root / "e2e-smoke"
            manifest = json.loads((outdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["game"]["version"], "0.2.0")
            self.assertEqual(manifest["game"]["rules"]["match"]["max_ticks"], 28)
            self.assertEqual(manifest["result"]["ticks"], 28)
            self.assertEqual(manifest["result"]["end_reason"], "tick_cap")
            self.assertEqual(manifest["counts"]["missed_inputs"], 0)
            self.assertEqual(manifest["counts"]["states"], 29)
            self.assertEqual(manifest["counts"]["frames"], 8)  # ticks 0,4,...,28
            self.assertEqual(len(manifest["network"]["clients"]), 2)
            remotes = [c["remote"] for c in manifest["network"]["clients"]]
            self.assertEqual(len(set(remotes)), 2)
            clients = {c["slot"]: c for c in manifest["network"]["clients"]}
            self.assertEqual(clients[1]["input_packets"], 28)
            self.assertEqual(clients[2]["input_packets"], 28)
            self.assertEqual(manifest["game"]["rules"]["head_on_same_cell_is_lethal"], True)

            report = verify_trajectory(outdir, check_render=True, require_clean_git=False)
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["details"]["ticks_replayed"], 28)
            self.assertEqual(report["details"]["frames_rendered"], 8)
            self.assertEqual(report["audit"]["alive_overlap_ticks"], 0)

            # tamper with one state row: the verifier must reject the trajectory
            tampered = Path(tmp) / "tampered"
            shutil.copytree(outdir, tampered)
            states_path = tampered / "states.jsonl"
            lines = states_path.read_text(encoding="utf-8").splitlines()
            row = json.loads(lines[1])
            row["state"]["players"][0]["x"] += 1
            lines[1] = json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            states_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            bad = verify_trajectory(tampered, check_render=False, require_clean_git=False)
            self.assertFalse(bad["ok"])
            self.assertTrue(any("hash mismatch" in e or "replay state mismatch" in e for e in bad["errors"]), bad["errors"])

            # tamper with one frame PNG: decoded pixels no longer match the index
            tampered_frame = Path(tmp) / "tampered-frame"
            shutil.copytree(outdir, tampered_frame)
            png = tampered_frame / "frames" / "frame_00004.png"
            png.write_bytes(png.read_bytes() + b"\x00")
            bad_frame = verify_trajectory(tampered_frame, check_render=True, require_clean_git=False)
            self.assertFalse(bad_frame["ok"])
            self.assertTrue(any("frame 4" in e for e in bad_frame["errors"]), bad_frame["errors"])


if __name__ == "__main__":
    unittest.main()
