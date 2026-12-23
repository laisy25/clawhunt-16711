"""Trajectory writer: one directory per recorded match.

The writer is the only component that writes trajectory files.  It stores the
per-tick inputs that were actually applied, the full resulting state, the
events emitted by the simulation, aligned frames and a manifest with hashes.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import json
import subprocess
import time
from pathlib import Path

from PIL import Image

from .render import RENDERER, canvas_size, render_frame
from .sim import (
    EMPTY_INPUT,
    input_text,
    normalize_inputs,
    result_summary,
    sha256_json,
    sha256_text,
    state_hash,
)

SCHEMA = "clawhunt.playtrajectory/1"
MATERIAL_TYPE = "multiplayer_playthrough_trajectory"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def utc_now() -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)


def git_provenance(project_root=None) -> dict:
    root = Path(project_root) if project_root else PROJECT_ROOT

    def run(*args):
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""

    commit = run("rev-parse", "HEAD")
    return {
        "commit": commit or None,
        "tag": run("describe", "--tags", "--exact-match", "HEAD") or None,
        "branch": run("rev-parse", "--abbrev-ref", "HEAD") or None,
        "dirty": bool(run("status", "--porcelain", "--untracked-files=no")),
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class TrajectoryWriter:
    def __init__(
        self,
        outdir,
        rules,
        match_id: str,
        seed: int,
        scenario: str,
        names: dict,
        strategies: dict,
        project_root=None,
    ):
        self.outdir = Path(outdir)
        if self.outdir.exists():
            raise FileExistsError("trajectory directory already exists: %s" % (self.outdir,))
        (self.outdir / "frames").mkdir(parents=True)
        self.rules = rules
        self.rules_hash = sha256_json(rules)
        self.match_id = match_id
        self.seed = seed
        self.scenario = scenario
        self.names = {str(k): str(v) for k, v in names.items()}
        self.strategies = {str(k): str(v) for k, v in strategies.items()}
        self.project_root = project_root
        self.meta = {
            "match_id": match_id,
            "version": rules["version"],
            "names": self.names,
            "rules_hash": self.rules_hash,
            "renderer": RENDERER,
        }
        self.created_utc = utc_now()
        self.t0 = time.monotonic()
        self.frame_every = rules["frame_every_n_ticks"]
        self.rate = rules["tick_rate_hz"]
        self.inputs_rows = []
        self.states_rows = []
        self.events = []
        self.frames_rows = []
        self.csv_rows = []

    # ------------------------------------------------------------------ rows
    def add_event(self, event):
        self.events.append(dict(event))

    def _write_frame(self, state, inputs, hash_hex):
        tick = state["tick"]
        img = render_frame(state, inputs, self.meta, self.rules)
        rel = "frames/frame_%05d.png" % tick
        path = self.outdir / rel
        img.save(path, format="PNG")
        rgb = img.convert("RGB")
        pixels_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
        row = {
            "tick": tick,
            "file": rel,
            "file_sha256": _sha256_file(path),
            "pixels_sha256": pixels_sha,
            "width": rgb.width,
            "height": rgb.height,
            "state_hash": hash_hex,
        }
        self.frames_rows.append(row)
        return rel

    def _append_csv(self, state, inputs, hash_hex, frame_file):
        tick = state["tick"]
        players = {p["slot"]: p for p in state["players"]}
        time_ms = tick * 1000.0 / self.rate
        self.csv_rows.append(
            [
                str(tick),
                "%.1f" % time_ms,
                frame_file or "",
                input_text(inputs["1"]),
                input_text(inputs["2"]),
                str(players[1]["score"]),
                str(players[2]["score"]),
                hash_hex,
            ]
        )

    def add_initial(self, state, events=()):
        for event in events:
            self.add_event(event)
        empty = normalize_inputs({})
        self.inputs_rows.append(
            {
                "tick": 0,
                "inputs": empty,
                "inputs_text": {s: input_text(empty[s]) for s in ("1", "2")},
                "received": {"1": False, "2": False},
                "arrival_ms": {"1": None, "2": None},
            }
        )
        hash_hex = state_hash(state)
        self.states_rows.append(
            {"tick": 0, "hash": hash_hex, "wall_ms": 0.0, "state": state}
        )
        frame_file = self._write_frame(state, empty, hash_hex)
        self._append_csv(state, empty, hash_hex, frame_file)

    def add_tick(self, state, inputs, received, arrival_ms, events=()):
        tick = state["tick"]
        norm = normalize_inputs(inputs)
        self.inputs_rows.append(
            {
                "tick": tick,
                "inputs": norm,
                "inputs_text": {s: input_text(norm[s]) for s in ("1", "2")},
                "received": {s: bool(received.get(s, False)) for s in ("1", "2")},
                "arrival_ms": {
                    s: (None if arrival_ms.get(s) is None else round(float(arrival_ms[s]), 3))
                    for s in ("1", "2")
                },
            }
        )
        for event in events:
            self.add_event(event)
        hash_hex = state_hash(state)
        self.states_rows.append(
            {
                "tick": tick,
                "hash": hash_hex,
                "wall_ms": round((time.monotonic() - self.t0) * 1000.0, 3),
                "state": state,
            }
        )
        frame_file = ""
        if tick % self.frame_every == 0 or state["finished"]:
            frame_file = self._write_frame(state, norm, hash_hex)
        self._append_csv(state, norm, hash_hex, frame_file)

    # --------------------------------------------------------------- finalise
    def finalize(self, network: dict, wall_duration_ms: float):
        events = sorted(self.events, key=lambda e: e["tick"])

        def write_jsonl(name, rows):
            path = self.outdir / name
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                for row in rows:
                    handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True))
                    handle.write("\n")

        write_jsonl("inputs.jsonl", self.inputs_rows)
        write_jsonl("states.jsonl", self.states_rows)
        write_jsonl("events.jsonl", events)
        write_jsonl("frames.jsonl", self.frames_rows)

        csv_path = self.outdir / "trajectory.csv"
        with open(csv_path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(
                ["tick", "time_ms", "frame_file", "input_p1", "input_p2", "score_p1", "score_p2", "state_hash"]
            )
            writer.writerows(self.csv_rows)

        final_state = self.states_rows[-1]["state"]
        last_tick = final_state["tick"]
        result = result_summary(final_state)
        result["ticks"] = last_tick
        result["duration_ms"] = round(last_tick * 1000.0 / self.rate, 1)
        result["wall_duration_ms"] = round(wall_duration_ms, 1)
        sim_types = {"round_start", "storm", "blink", "death", "head_on", "round_end", "match_end"}
        manifest = {
            "schema": SCHEMA,
            "material_type": MATERIAL_TYPE,
            "match_id": self.match_id,
            "scenario": self.scenario,
            "created_utc": self.created_utc,
            "ended_utc": utc_now(),
            "game": {
                "id": self.rules["game"]["id"],
                "title": self.rules["game"]["title"],
                "difficulty": self.rules["game"]["difficulty"],
                "version": self.rules["version"],
                "git_commit": None,
                "git_tag": None,
                "git_branch": None,
                "git_dirty": None,
                "renderer": RENDERER,
                "rules": self.rules,
                "rules_hash": self.rules_hash,
                "seed": self.seed,
                "tick_rate_hz": self.rate,
                "frame_rate_hz": self.rate / float(self.frame_every),
                "frame_every_n_ticks": self.frame_every,
                "canvas": dict(zip(("width", "height"), canvas_size(self.rules))),
            },
            "players": [
                {
                    "slot": int(slot),
                    "name": self.names[slot],
                    "strategy": self.strategies[slot],
                    "kind": "deterministic bot client (independent process)",
                }
                for slot in ("1", "2")
            ],
            "network": network,
            "result": result,
            "alignment": {
                "tick_rate_hz": self.rate,
                "frame_every_n_ticks": self.frame_every,
                "frame_ticks": "tick % frame_every_n_ticks == 0, plus the final tick",
                "tick0": "initial state, empty input, always framed",
                "input_semantics": "inputs.jsonl tick t is the input applied by step() to produce state[t]; it was chosen from state[t-1]",
                "state_hash": "sha256 of canonical JSON (sorted keys, no extra whitespace, UTF-8)",
                "pixels_sha256": "sha256 of RGB bytes decoded from the PNG",
                "frame_rule": "frames/frame_{tick:05d}.png == render(state[tick], inputs[tick])",
                "replay": "state[0] + inputs[1..N] -> state[N]; all states, frames and csv rows must agree",
                "sim_event_types": sorted(sim_types),
            },
            "counts": {
                "ticks": last_tick,
                "states": len(self.states_rows),
                "input_rows": len(self.inputs_rows),
                "frames": len(self.frames_rows),
                "events": len(events),
                "sim_events": sum(1 for e in events if e["type"] in sim_types),
                "network_events": sum(1 for e in events if e["type"] not in sim_types),
                "missed_inputs": network.get("missed_inputs", 0),
                "blink_events": sum(1 for e in events if e["type"] == "blink"),
                "death_events": sum(1 for e in events if e["type"] == "death"),
                "head_on_events": sum(1 for e in events if e["type"] == "head_on"),
                "storm_events": sum(1 for e in events if e["type"] == "storm"),
                "round_end_events": sum(1 for e in events if e["type"] == "round_end"),
            },
            "files": {
                "inputs": "inputs.jsonl",
                "states": "states.jsonl",
                "events": "events.jsonl",
                "frames_index": "frames.jsonl",
                "trajectory_csv": "trajectory.csv",
                "frames_dir": "frames",
                "manifest": "manifest.json",
            },
            "file_hashes": {
                "inputs.jsonl": _sha256_file(self.outdir / "inputs.jsonl"),
                "states.jsonl": _sha256_file(self.outdir / "states.jsonl"),
                "events.jsonl": _sha256_file(self.outdir / "events.jsonl"),
                "frames.jsonl": _sha256_file(self.outdir / "frames.jsonl"),
                "trajectory.csv": _sha256_file(csv_path),
            },
        }

        provenance = git_provenance(self.project_root)
        manifest["game"]["git_commit"] = provenance["commit"]
        manifest["game"]["git_tag"] = provenance["tag"]
        manifest["game"]["git_branch"] = provenance["branch"]
        manifest["game"]["git_dirty"] = provenance["dirty"]

        with open(self.outdir / "manifest.json", "w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return manifest
