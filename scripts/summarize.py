#!/usr/bin/env python
"""Summarise the delivered trajectories into evidence/summary.json."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def dir_stats(path: Path):
    files = [p for p in path.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Summarise trajectory directories")
    parser.add_argument("--trajectories-root", default=str(ROOT / "data" / "trajectories"))
    parser.add_argument("--verification", default=str(ROOT / "evidence" / "verification.json"))
    parser.add_argument("--out", default=str(ROOT / "evidence" / "summary.json"))
    args = parser.parse_args(argv)

    root = Path(args.trajectories_root)
    verification = {}
    if Path(args.verification).is_file():
        verification = json.loads(Path(args.verification).read_text(encoding="utf-8"))
    audits = {t["path"]: t.get("audit") for t in verification.get("trajectories", [])}
    verified = {t["path"]: t for t in verification.get("trajectories", [])}

    rows = []
    for path in sorted(p for p in root.iterdir() if (p / "manifest.json").is_file()):
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        result = manifest["result"]
        counts = manifest["counts"]
        file_count, size_bytes = dir_stats(path)
        audit = audits.get(path.name) or {}
        rules = manifest["game"]["rules"]
        fixed_flags = bool(rules.get("head_on_same_cell_is_lethal")) and bool(rules.get("blink_requires_clear_path"))
        material_role = "full_match" if fixed_flags else "defect_reproduction"
        rows.append(
            {
                "match_id": manifest["match_id"],
                "version": manifest["game"]["version"],
                "material_role": material_role,
                "expected_audit": (not fixed_flags),
                "difficulty": manifest["game"]["difficulty"],
                "scenario": manifest["scenario"],
                "seed": manifest["game"]["seed"],
                "git_tag": manifest["game"]["git_tag"],
                "git_commit": manifest["game"]["git_commit"],
                "rules_hash": manifest["game"]["rules_hash"],
                "players": [
                    {"slot": p["slot"], "name": p["name"], "strategy": p["strategy"]}
                    for p in manifest["players"]
                ],
                "winner": result["winner"],
                "scores": result["scores"],
                "rounds": result["rounds"],
                "end_reason": result["end_reason"],
                "ticks": counts["ticks"],
                "duration_ms": result["duration_ms"],
                "wall_duration_ms": result["wall_duration_ms"],
                "frames": counts["frames"],
                "sim_events": counts["sim_events"],
                "events": counts["events"],
                "missed_inputs": counts["missed_inputs"],
                "blinks": counts["blink_events"],
                "deaths": counts["death_events"],
                "storm_events": counts["storm_events"],
                "round_end_events": counts["round_end_events"],
                "alive_overlap_ticks": audit.get("alive_overlap_ticks"),
                "blink_path_violations": audit.get("blink_path_violations"),
                "verified_ok": verified.get(path.name, {}).get("ok"),
                "files": file_count,
                "bytes": size_bytes,
                "frame_bytes": sum(p.stat().st_size for p in (path / "frames").glob("*.png")),
            }
        )

    totals = {
        "trajectories": len(rows),
        "full_match_trajectories": sum(1 for r in rows if r["material_role"] == "full_match"),
        "defect_reproduction_trajectories": sum(1 for r in rows if r["material_role"] == "defect_reproduction"),
        "ticks": sum(r["ticks"] for r in rows),
        "frames": sum(r["frames"] for r in rows),
        "files": sum(r["files"] for r in rows),
        "bytes": sum(r["bytes"] for r in rows),
        "frame_bytes": sum(r["frame_bytes"] for r in rows),
        "blinks": sum(r["blinks"] for r in rows),
        "deaths": sum(r["deaths"] for r in rows),
        "storm_events": sum(r["storm_events"] for r in rows),
        "missed_inputs": sum(r["missed_inputs"] for r in rows),
        "alive_overlap_ticks": sum(r["alive_overlap_ticks"] or 0 for r in rows),
        "blink_path_violations": sum(r["blink_path_violations"] or 0 for r in rows),
    }
    summary = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "material_policy": {
            "full_match": "rule profile with head_on_same_cell_is_lethal=true and blink_requires_clear_path=true; any overlap or blink-path violation is a verification error",
            "defect_reproduction": "rule profile with legacy flags false; its overlap/blink-path audit counts are expected evidence of the reproduced defects, not verification errors",
        },
        "totals": totals,
        "trajectories": rows,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print("| match_id | version | role | seed | players | ticks | rounds | result | frames | blinks | storms | overlaps |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        players = " vs ".join(p["name"] for p in row["players"])
        winner = ("P%s" % row["winner"]) if row["winner"] else "draw"
        print(
            "| %s | %s | %s | %s | %s | %s | %s | %s (%s %s:%s) | %s | %s | %s | %s |"
            % (
                row["match_id"],
                row["version"],
                row["material_role"],
                row["seed"],
                players,
                row["ticks"],
                row["rounds"],
                winner,
                row["end_reason"],
                row["scores"]["1"],
                row["scores"]["2"],
                row["frames"],
                row["blinks"],
                row["storm_events"],
                row["alive_overlap_ticks"],
            )
        )
    print(
        "totals: trajectories=%d ticks=%d frames=%d files=%d bytes=%d (frames %d bytes) blinks=%d storms=%d missed=%d"
        % (
            totals["trajectories"],
            totals["ticks"],
            totals["frames"],
            totals["files"],
            totals["bytes"],
            totals["frame_bytes"],
            totals["blinks"],
            totals["storm_events"],
            totals["missed_inputs"],
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
