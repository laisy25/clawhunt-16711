#!/usr/bin/env python
"""Verify one trajectory directory against its own manifest.

Checks, in order: manifest/file hashes, initial state, full deterministic
replay of every tick, event stream, frame pixels re-rendered from recorded
states, CSV alignment, result, counts and network evidence.  Rule audits flag
head-on overlaps, blink paths crossing blocked cells and players standing in
storm cells; under a rules snapshot whose flags say these are fixed, any
finding is an error, while under the legacy v0.1.0 flags they are reported as
reproduced defects.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image  # noqa: E402

from crosswire.render import RENDERER, canvas_size, render_frame  # noqa: E402
from crosswire.sim import (  # noqa: E402
    alive_overlap,
    blink_path_clear,
    initial_state,
    input_text,
    normalize_inputs,
    sha256_json,
    start_state,
    state_hash,
    step,
    storm_margin,
)

SCHEMA = "clawhunt.playtrajectory/1"
SIM_TYPES = {"round_start", "storm", "blink", "death", "head_on", "round_end", "match_end"}
NETWORK_TYPES = {"client_join", "server_match_start", "missed_input"}
CSV_HEADER = ["tick", "time_ms", "frame_file", "input_p1", "input_p2", "score_p1", "score_p2", "state_hash"]


def _read_jsonl(path: Path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as exc:
                raise ValueError("%s line %d is not valid JSON: %s" % (path.name, line_no, exc))
    return rows


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git(project_root: Path, *args) -> str:
    proc = subprocess.run(
        ["git", "-C", str(project_root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def verify_trajectory(outdir, check_render=True, require_clean_git=False, project_root=None) -> dict:
    outdir = Path(outdir)
    project_root = Path(project_root) if project_root else ROOT
    # Never expose machine-specific absolute paths in reports.  Trajectories under
    # the project are shown relative to the project root; anything else (for example
    # a temporary test directory) is shown by its directory name only.
    try:
        display_path = outdir.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        display_path = outdir.name
    errors = []
    warnings = []
    details = {}
    audit = {}

    def fail(message):
        errors.append(message)

    manifest_path = outdir / "manifest.json"
    if not manifest_path.is_file():
        return {"trajectory": display_path, "ok": False, "errors": ["manifest.json missing"], "warnings": [], "audit": {}}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    game = manifest.get("game", {})
    rules = game.get("rules", {})
    version = game.get("version")
    tick_rate = rules.get("tick_rate_hz")
    frame_every = rules.get("frame_every_n_ticks")
    blob = {
        "match_id": manifest.get("match_id"),
        "version": version,
        "renderer": game.get("renderer"),
        "rules_hash": game.get("rules_hash"),
        "seed": game.get("seed"),
        "tick_rate_hz": tick_rate,
        "frame_every_n_ticks": frame_every,
        "rule_flags": {
            "head_on_same_cell_is_lethal": rules.get("head_on_same_cell_is_lethal"),
            "blink_requires_clear_path": rules.get("blink_requires_clear_path"),
        },
    }

    if manifest.get("schema") != SCHEMA:
        fail("manifest.schema is %r" % (manifest.get("schema"),))
    if manifest.get("material_type") != "multiplayer_playthrough_trajectory":
        fail("manifest.material_type is %r" % (manifest.get("material_type"),))
    if game.get("renderer") != RENDERER:
        fail("renderer mismatch: %r" % (game.get("renderer"),))
    if sha256_json(rules) != game.get("rules_hash"):
        fail("rules_hash does not match embedded rules")
    if rules.get("version") != version:
        fail("game.version %r != rules.version %r" % (version, rules.get("version")))
    if tick_rate != 20 or frame_every != 4:
        fail("expected 20 Hz / every 4 ticks, got %r / %r" % (tick_rate, frame_every))

    # ---------------------------------------------------------------- files
    for name, expected in (manifest.get("file_hashes") or {}).items():
        path = outdir / name
        if not path.is_file():
            fail("missing file: %s" % (name,))
            continue
        actual = _sha256_file(path)
        if actual != expected:
            fail("file hash mismatch for %s" % (name,))

    try:
        inputs_rows = _read_jsonl(outdir / "inputs.jsonl")
        states_rows = _read_jsonl(outdir / "states.jsonl")
        events_rows = _read_jsonl(outdir / "events.jsonl")
        frames_rows = _read_jsonl(outdir / "frames.jsonl")
    except (OSError, ValueError) as exc:
        return {"trajectory": display_path, "ok": False, "errors": errors + [str(exc)], "warnings": warnings, "audit": audit, "details": blob}

    if not states_rows:
        return {"trajectory": display_path, "ok": False, "errors": errors + ["states.jsonl is empty"], "warnings": warnings, "audit": audit, "details": blob}

    last_tick = states_rows[-1]["tick"]
    expected_ticks = list(range(0, last_tick + 1))
    if [r.get("tick") for r in states_rows] != expected_ticks:
        fail("states.jsonl ticks are not contiguous 0..%d" % last_tick)
    if [r.get("tick") for r in inputs_rows] != expected_ticks:
        fail("inputs.jsonl ticks are not contiguous 0..%d" % last_tick)

    # ---------------------------------------------------- hashes and initial
    for row in states_rows:
        if row.get("hash") != state_hash(row.get("state")):
            fail("state hash mismatch at tick %r" % (row.get("tick"),))
    for row in inputs_rows:
        for slot in ("1", "2"):
            if row.get("inputs_text", {}).get(slot) != input_text(row["inputs"][slot]):
                fail("inputs_text mismatch at tick %r slot %s" % (row.get("tick"), slot))

    expected_initial = initial_state(rules)
    if states_rows[0].get("state") != expected_initial:
        fail("states[0] does not equal initial_state(rules)")
    if normalize_inputs(inputs_rows[0].get("inputs")) != normalize_inputs({}):
        fail("tick 0 inputs are not empty")

    # ------------------------------------------------------------- replay
    state = states_rows[0]["state"]
    replayed_events = [{"tick": 0, "type": "round_start", "round": 1}]
    replay_ok = 0
    overlaps = []
    blink_violations = []
    storm_standing = []
    for row in states_rows[1:]:
        tick = row["tick"]
        inputs = inputs_rows[tick]["inputs"]
        previous = state
        effective_previous = start_state(previous, rules)
        state, sim_events = step(state, inputs, rules)
        if state != row["state"]:
            fail("replay state mismatch at tick %d" % tick)
            break
        replay_ok += 1
        replayed_events.extend(sim_events)
        for event in sim_events:
            if event["type"] == "blink":
                clear = blink_path_clear(effective_previous, event["path"], rules)
                slot = event["slot"]
                player = next(p for p in effective_previous["players"] if p["slot"] == slot)
                if [player["x"], player["y"]] != event["from"]:
                    fail("blink event at tick %d does not start at the pre-move player cell" % tick)
                if len(event["path"]) != rules["blink"]["cells"]:
                    fail("blink event at tick %d has wrong path length" % tick)
                if not clear:
                    blink_violations.append(
                        {
                            "tick": tick,
                            "slot": slot,
                            "from": event["from"],
                            "to": event["to"],
                            "path": event["path"],
                        }
                    )
                    if rules.get("blink_requires_clear_path"):
                        fail("blink path crosses a blocked cell at tick %d slot %d" % (tick, slot))
        overlap = alive_overlap(state)
        if overlap is not None:
            overlaps.append({"tick": tick, "at": overlap})
            if rules.get("head_on_same_cell_is_lethal"):
                fail("both players alive on the same cell at tick %d (%r)" % (tick, overlap))
        if state["storm"] != storm_margin(state["round_tick"], rules):
            fail("storm margin disagrees with round_tick at tick %d" % tick)
        margin = state["storm"]
        width = rules["grid"]["width"]
        height = rules["grid"]["height"]
        for player in state["players"]:
            if not player["alive"]:
                continue
            if (
                player["x"] < margin
                or player["y"] < margin
                or player["x"] >= width - margin
                or player["y"] >= height - margin
            ):
                storm_standing.append({"tick": tick, "slot": player["slot"], "at": [player["x"], player["y"]]})
                fail("alive player %d stands in the storm at tick %d" % (player["slot"], tick))

    details["ticks_replayed"] = replay_ok
    details["tick_count"] = last_tick

    # ------------------------------------------------------------- events
    recorded_sim = [e for e in events_rows if e.get("type") in SIM_TYPES]
    recorded_other = [e for e in events_rows if e.get("type") not in SIM_TYPES]
    if recorded_sim != replayed_events:
        fail(
            "recorded simulation events differ from replayed events (recorded=%d replayed=%d)"
            % (len(recorded_sim), len(replayed_events))
        )
    unknown = sorted({e.get("type") for e in events_rows if e.get("type") not in SIM_TYPES | NETWORK_TYPES})
    if unknown:
        fail("unknown event types: %r" % (unknown,))
    if [e.get("tick") for e in events_rows] != sorted(e.get("tick") for e in events_rows):
        fail("events.jsonl is not ordered by tick")

    missed_events = [e for e in recorded_other if e.get("type") == "missed_input"]
    if len(missed_events) != manifest.get("network", {}).get("missed_inputs"):
        fail("missed_input event count disagrees with manifest.network.missed_inputs")
    if len(missed_events) != manifest.get("counts", {}).get("missed_inputs"):
        fail("missed_input event count disagrees with manifest.counts.missed_inputs")
    missed_by_slot = {1: 0, 2: 0}
    for event in missed_events:
        missed_by_slot[event.get("slot")] = missed_by_slot.get(event.get("slot"), 0) + 1
    for client in manifest.get("network", {}).get("clients", []):
        slot = client.get("slot")
        if client.get("missed_inputs") != missed_by_slot.get(slot, 0):
            fail("client %r missed_inputs disagrees with missed_input events" % (slot,))
    # a missed input must have been recorded as empty input with received=false
    missed_keys = {(e["tick"], e["slot"]) for e in missed_events}
    for row in inputs_rows[1:]:
        for slot in (1, 2):
            received = bool(row.get("received", {}).get(str(slot)))
            if (row["tick"], slot) in missed_keys and received:
                fail("tick %d slot %d has a missed_input event but received=true" % (row["tick"], slot))
            if not received:
                if (row["tick"], slot) not in missed_keys:
                    fail("tick %d slot %d received=false without a missed_input event" % (row["tick"], slot))
                if any(row["inputs"][str(slot)].values()):
                    fail("tick %d slot %d missed input is not empty" % (row["tick"], slot))

    # ------------------------------------------------------------- frames
    expected_frame_ticks = [t for t in expected_ticks if t % frame_every == 0 or t == last_tick]
    if [r.get("tick") for r in frames_rows] != expected_frame_ticks:
        fail("frames.jsonl ticks do not match the frame rule")
    frames_checked = 0
    frames_rendered = 0
    expected_w, expected_h = canvas_size(rules)
    names = {str(p["slot"]): p["name"] for p in manifest.get("players", [])}
    meta = {
        "match_id": manifest.get("match_id"),
        "version": version,
        "names": names,
        "rules_hash": game.get("rules_hash"),
        "renderer": RENDERER,
    }
    frames_by_tick = {e["tick"]: e for e in frames_rows}
    for tick in expected_frame_ticks:
        entry = frames_by_tick.get(tick)
        if entry is None:
            fail("no frame index entry for tick %d" % tick)
            continue
        rel = "frames/frame_%05d.png" % tick
        if entry.get("file") != rel:
            fail("frame file name at tick %d is %r" % (tick, entry.get("file")))
        path = outdir / rel
        if not path.is_file():
            fail("missing frame file %s" % rel)
            continue
        frames_checked += 1
        if entry.get("state_hash") != states_rows[tick].get("hash"):
            fail("frame %d state_hash disagrees with states.jsonl" % tick)
        if entry.get("file_sha256") != _sha256_file(path):
            fail("frame %d file_sha256 disagrees with the PNG bytes" % tick)
        if (entry.get("width"), entry.get("height")) != (expected_w, expected_h):
            fail("frame %d declared size is not %dx%d" % (tick, expected_w, expected_h))
        try:
            image = Image.open(path)
            rgb = image.convert("RGB")
        except OSError as exc:
            fail("frame %d cannot be decoded: %s" % (tick, exc))
            continue
        if rgb.size != (expected_w, expected_h):
            fail("frame %d pixel size is %r" % (tick, rgb.size))
        pixels_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
        if pixels_sha != entry.get("pixels_sha256"):
            fail("frame %d pixel hash disagrees with decoded RGB bytes" % tick)
        if check_render:
            tick_inputs = normalize_inputs(inputs_rows[tick]["inputs"])
            reproduced = render_frame(states_rows[tick]["state"], tick_inputs, meta, rules)
            reproduced_sha = hashlib.sha256(reproduced.convert("RGB").tobytes()).hexdigest()
            frames_rendered += 1
            if reproduced_sha != entry.get("pixels_sha256"):
                fail("frame %d re-render does not match recorded pixels" % tick)
    details["frames_checked"] = frames_checked
    details["frames_rendered"] = frames_rendered

    # ---------------------------------------------------------------- csv
    csv_path = outdir / "trajectory.csv"
    if csv_path.is_file():
        with open(csv_path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            rows = list(reader)
        if not rows or rows[0] != CSV_HEADER:
            fail("trajectory.csv header mismatch")
        body = rows[1:]
        if len(body) != last_tick + 1:
            fail("trajectory.csv has %d data rows, expected %d" % (len(body), last_tick + 1))
        frame_ticks = {e["tick"] for e in frames_rows}
        for index, row in enumerate(body):
            if len(row) != 8:
                fail("trajectory.csv row %d has %d columns" % (index, len(row)))
                continue
            tick = index
            if row[0] != str(tick):
                fail("trajectory.csv row %d has tick %r" % (index, row[0]))
            try:
                time_ms = float(row[1])
            except ValueError:
                fail("trajectory.csv row %d has bad time" % index)
                time_ms = -1.0
            if abs(time_ms - tick * 1000.0 / tick_rate) > 1e-6:
                fail("trajectory.csv row %d time_ms %r is not tick * 1000 / rate" % (index, row[1]))
            expected_frame = ("frames/frame_%05d.png" % tick) if tick in frame_ticks else ""
            if row[2] != expected_frame:
                fail("trajectory.csv row %d frame_file is %r, expected %r" % (index, row[2], expected_frame))
            state_row = states_rows[tick]
            for col, slot in ((3, "1"), (4, "2")):
                if row[col] != input_text(inputs_rows[tick]["inputs"][slot]):
                    fail("trajectory.csv row %d input for slot %s is %r" % (index, slot, row[col]))
            players = {str(p["slot"]): p for p in state_row["state"]["players"]}
            if row[5] != str(players["1"]["score"]) or row[6] != str(players["2"]["score"]):
                fail("trajectory.csv row %d scores disagree with states.jsonl" % index)
            if row[7] != state_row["hash"]:
                fail("trajectory.csv row %d state_hash disagrees with states.jsonl" % index)
    else:
        fail("trajectory.csv missing")

    # ------------------------------------------------------------- result
    final_state = states_rows[-1]["state"]
    result = manifest.get("result", {})
    final_scores = {str(p["slot"]): p["score"] for p in final_state["players"]}
    if not final_state.get("finished"):
        fail("final state is not finished")
    if result.get("ticks") != last_tick:
        fail("manifest.result.ticks %r != last tick %r" % (result.get("ticks"), last_tick))
    if result.get("final_state_hash") != states_rows[-1]["hash"]:
        fail("manifest.result.final_state_hash disagrees with final state")
    for key in ("winner", "end_reason", "finished"):
        if result.get(key) != final_state.get(key):
            fail("manifest.result.%s disagrees with final state" % key)
    if result.get("scores") != final_scores:
        fail("manifest.result.scores disagrees with final state")
    if result.get("rounds") != final_state.get("round"):
        fail("manifest.result.rounds disagrees with final state")
    if abs(float(result.get("duration_ms", -1)) - last_tick * 1000.0 / tick_rate) > 0.051:
        fail("manifest.result.duration_ms is not derived from ticks")
    wall_ms = float(result.get("wall_duration_ms", 0))
    if wall_ms < float(result.get("duration_ms", 0)) - 50.0:
        fail("wall_duration_ms %.1f is below nominal duration minus 50 ms" % wall_ms)
    match_ends = [e for e in events_rows if e.get("type") == "match_end"]
    if len(match_ends) != 1 or match_ends[0]["tick"] != last_tick:
        fail("expected exactly one match_end event at the final tick")
    else:
        match_end = match_ends[0]
        if match_end.get("winner") != final_state.get("winner") or match_end.get("end_reason") != final_state.get("end_reason"):
            fail("match_end event disagrees with final state")
        if match_end.get("scores") != final_scores:
            fail("match_end scores disagree with final state")

    # ------------------------------------------------------------- counts
    counts = manifest.get("counts", {})
    actual_counts = {
        "ticks": last_tick,
        "states": len(states_rows),
        "input_rows": len(inputs_rows),
        "frames": len(frames_rows),
        "events": len(events_rows),
        "sim_events": len(recorded_sim),
        "network_events": len(recorded_other),
        "missed_inputs": len(missed_events),
        "blink_events": sum(1 for e in recorded_sim if e["type"] == "blink"),
        "death_events": sum(1 for e in recorded_sim if e["type"] == "death"),
        "head_on_events": sum(1 for e in recorded_sim if e["type"] == "head_on"),
        "storm_events": sum(1 for e in recorded_sim if e["type"] == "storm"),
        "round_end_events": sum(1 for e in recorded_sim if e["type"] == "round_end"),
    }
    for key, value in actual_counts.items():
        if counts.get(key) != value:
            fail("manifest.counts.%s = %r, actual %r" % (key, counts.get(key), value))

    # ------------------------------------------------------------ network
    network = manifest.get("network", {})
    clients = network.get("clients", [])
    if network.get("protocol") != "ndjson-over-tcp":
        fail("unexpected network.protocol")
    if [c.get("slot") for c in clients] != [1, 2]:
        fail("network.clients must list slots [1, 2]")
    remotes = [c.get("remote") for c in clients]
    if len(set(remotes)) != 2:
        fail("the two clients do not have distinct loopback endpoints: %r" % (remotes,))
    for client in clients:
        expected_packets = last_tick - missed_by_slot.get(client.get("slot"), 0)
        if client.get("input_packets") != expected_packets:
            fail("client %r input_packets %r != %d" % (client.get("slot"), client.get("input_packets"), expected_packets))
        if not expected_packets > 0:
            fail("client %r sent no inputs" % (client.get("slot"),))
    if network.get("input_lead_ticks") != 0:
        fail("network.input_lead_ticks should be 0")
    if not network.get("match_started_utc") or not network.get("match_ended_utc"):
        fail("network match timestamps missing")

    # ------------------------------------------------------- provenance
    commit = game.get("git_commit")
    tag = game.get("git_tag")
    dirty = game.get("git_dirty")
    details["git"] = {"commit": commit, "tag": tag, "branch": game.get("git_branch"), "dirty": dirty}
    if require_clean_git:
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
            fail("git_commit is not a 40-hex commit id")
        if dirty is not False:
            fail("trajectory was recorded from a dirty tracked tree")
        if tag:
            tag_commit = _git(project_root, "rev-parse", "%s^{commit}" % tag)
            if tag_commit != commit:
                fail("tag %s points at %s, manifest records %s" % (tag, tag_commit[:12], str(commit)[:12]))
        elif not commit:
            fail("no git provenance recorded")
    else:
        if dirty is True:
            warnings.append("trajectory was recorded from a dirty tracked tree")
        if not commit:
            warnings.append("no git_commit recorded")

    audit = {
        "alive_overlap_ticks": len(overlaps),
        "alive_overlaps_first": overlaps[:8],
        "blink_path_violations": len(blink_violations),
        "blink_path_violations_first": blink_violations[:6],
        "alive_players_in_storm": len(storm_standing),
        "legacy_bug_expected": {
            "head_on_not_lethal": rules.get("head_on_same_cell_is_lethal") is False,
            "blink_ignores_path": rules.get("blink_requires_clear_path") is False,
        },
    }
    details["counts"] = actual_counts
    details["result"] = result
    details["audit"] = audit

    return {
        "trajectory": display_path,
        "match_id": manifest.get("match_id"),
        "version": version,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "details": details,
        "audit": audit,
        "blob": blob,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify one Crosswire Arena trajectory directory")
    parser.add_argument("trajectory", help="path to the trajectory directory (containing manifest.json)")
    parser.add_argument("--report", default=None, help="write the JSON report to this path")
    parser.add_argument("--no-render", action="store_true", help="skip re-rendering frames (still checks pixel hashes of decoded PNGs)")
    parser.add_argument("--require-clean-git", action="store_true", help="require clean, tag-resolvable git provenance")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    report = verify_trajectory(
        args.trajectory,
        check_render=not args.no_render,
        require_clean_git=args.require_clean_git,
    )
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if not args.quiet:
        details = report.get("details", {})
        result = details.get("result", {})
        audit = report.get("audit", {})
        print(
            "%s match=%s version=%s ticks=%s frames_checked=%s frames_rendered=%s replay_ok=%s"
            % (
                "OK" if report["ok"] else "FAIL",
                report.get("match_id"),
                report.get("version"),
                details.get("tick_count"),
                details.get("frames_checked"),
                details.get("frames_rendered"),
                details.get("ticks_replayed"),
            )
        )
        print(
            "   result: winner=%s scores=%s end_reason=%s rounds=%s"
            % (result.get("winner"), result.get("scores"), result.get("end_reason"), result.get("rounds"))
        )
        print(
            "   audits: alive_overlap_ticks=%d blink_path_violations=%d alive_in_storm=%d legacy_flags=%s"
            % (
                audit.get("alive_overlap_ticks", 0),
                audit.get("blink_path_violations", 0),
                audit.get("alive_players_in_storm", 0),
                audit.get("legacy_bug_expected"),
            )
        )
        for warning in report.get("warnings", []):
            print("   warning: %s" % warning)
        for error in report.get("errors", []):
            print("   error: %s" % error)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
