#!/usr/bin/env python
"""Verify every trajectory directory and write an aggregate report."""

from __future__ import annotations

import argparse
import datetime
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
SRC = ROOT / "src"
for entry in (str(SRC), str(SCRIPTS)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import PIL  # noqa: E402

from verify_trajectory import verify_trajectory  # noqa: E402


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify all Crosswire Arena trajectories")
    parser.add_argument("--trajectories-root", default=str(ROOT / "data" / "trajectories"))
    parser.add_argument("--report", default=str(ROOT / "evidence" / "verification.json"))
    parser.add_argument("--per-trajectory-dir", default=str(ROOT / "evidence"))
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true", help="do not require clean, tag-resolvable git provenance")
    args = parser.parse_args(argv)

    root = Path(args.trajectories_root)
    if not root.is_dir():
        print("trajectories root not found: %s" % (root,), file=sys.stderr)
        return 2
    dirs = sorted(p for p in root.iterdir() if (p / "manifest.json").is_file())
    if not dirs:
        print("no trajectory directories under %s" % (root,), file=sys.stderr)
        return 2

    per_dir = Path(args.per_trajectory_dir)
    per_dir.mkdir(parents=True, exist_ok=True)
    reports = []
    for path in dirs:
        report = verify_trajectory(
            path,
            check_render=not args.no_render,
            require_clean_git=not args.allow_dirty,
        )
        reports.append(report)
        report_path = per_dir / ("verify-%s.json" % (path.name,))
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        details = report.get("details", {})
        audit = report.get("audit", {})
        print(
            "%-6s %-32s version=%s ticks=%-4s frames=%-3s replay=%s overlaps=%s blink_violations=%s missed=%s"
            % (
                "OK" if report["ok"] else "FAIL",
                path.name,
                report.get("version"),
                details.get("tick_count"),
                details.get("frames_checked"),
                details.get("ticks_replayed"),
                audit.get("alive_overlap_ticks"),
                audit.get("blink_path_violations"),
                manifest_missed(path),
            )
        )
        for error in report.get("errors", [])[:8]:
            print("       error: %s" % (error,))
        for warning in report.get("warnings", [])[:4]:
            print("       warning: %s" % (warning,))

    total = {
        "ticks": 0,
        "states": 0,
        "frames": 0,
        "frames_rendered_and_matched": 0,
        "replay_ticks": 0,
        "missed_inputs": 0,
        "blinks": 0,
        "blink_path_violations": 0,
        "alive_overlap_ticks": 0,
        "storm_events": 0,
        "death_events": 0,
        "head_on_events": 0,
        "round_end_events": 0,
        "sim_events": 0,
    }
    legacy_audit = {"alive_overlap_ticks": 0, "blink_path_violations": 0}
    fixed_audit = {"alive_overlap_ticks": 0, "blink_path_violations": 0}
    for report in reports:
        details = report.get("details", {})
        counts = details.get("counts", {})
        audit = report.get("audit", {})
        flags = report.get("blob", {}).get("rule_flags", {})
        if flags.get("head_on_same_cell_is_lethal") is False or flags.get("blink_requires_clear_path") is False:
            legacy_audit["alive_overlap_ticks"] += audit.get("alive_overlap_ticks", 0)
            legacy_audit["blink_path_violations"] += audit.get("blink_path_violations", 0)
        if flags.get("head_on_same_cell_is_lethal") is True and flags.get("blink_requires_clear_path") is True:
            fixed_audit["alive_overlap_ticks"] += audit.get("alive_overlap_ticks", 0)
            fixed_audit["blink_path_violations"] += audit.get("blink_path_violations", 0)
        total["ticks"] += counts.get("ticks", 0)
        total["states"] += counts.get("states", 0)
        total["frames"] += counts.get("frames", 0)
        if report["ok"]:
            total["frames_rendered_and_matched"] += details.get("frames_rendered", 0)
        total["replay_ticks"] += details.get("ticks_replayed", 0)
        total["missed_inputs"] += counts.get("missed_inputs", 0)
        total["blinks"] += counts.get("blink_events", 0)
        total["blink_path_violations"] += audit.get("blink_path_violations", 0)
        total["alive_overlap_ticks"] += audit.get("alive_overlap_ticks", 0)
        total["storm_events"] += counts.get("storm_events", 0)
        total["death_events"] += counts.get("death_events", 0)
        total["head_on_events"] += counts.get("head_on_events", 0)
        total["round_end_events"] += counts.get("round_end_events", 0)
        total["sim_events"] += counts.get("sim_events", 0)

    aggregate = {
        "generated_utc": utc_now(),
        "environment": {
            "python": platform.python_version(),
            "pillow": PIL.__version__,
            "platform": platform.platform(),
        },
        "all_ok": all(r["ok"] for r in reports),
        "trajectory_count": len(reports),
        "require_clean_git": not args.allow_dirty,
        "render_checked": not args.no_render,
        "totals": total,
        "errors": [e for r in reports for e in r.get("errors", [])],
        "pass_policy": {
            "meaning": "ok/ALL OK means the trajectory is internally consistent with the rules snapshot recorded in its own manifest; it does not mean the ruleset has no defects",
            "legacy_profiles": {
                "rule": "profiles with head_on_same_cell_is_lethal=false or blink_requires_clear_path=false are defect-reproduction material",
                "treatment": "audit findings are expected evidence and are counted, not treated as verification errors",
                "alive_overlap_ticks": legacy_audit["alive_overlap_ticks"],
                "blink_path_violations": legacy_audit["blink_path_violations"],
            },
            "fixed_profiles": {
                "rule": "profiles with both flags true",
                "treatment": "any alive overlap, blocked blink path or alive player in the storm fails verification",
                "alive_overlap_ticks": fixed_audit["alive_overlap_ticks"],
                "blink_path_violations": fixed_audit["blink_path_violations"],
            },
        },
        "trajectories": [
            {
                "match_id": r.get("match_id"),
                "path": Path(r["trajectory"]).name,
                "version": r.get("version"),
                "ok": r["ok"],
                "ticks": r.get("details", {}).get("counts", {}).get("ticks"),
                "frames_checked": r.get("details", {}).get("frames_checked"),
                "frames_rendered": r.get("details", {}).get("frames_rendered"),
                "replay_ticks": r.get("details", {}).get("ticks_replayed"),
                "result": r.get("details", {}).get("result"),
                "audit": r.get("audit"),
                "git": r.get("details", {}).get("git"),
                "errors": r.get("errors", []),
                "warnings": r.get("warnings", []),
            }
            for r in reports
        ],
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(aggregate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        "ALL %s: trajectories=%d ticks=%d frames_rendered_and_matched=%d/%d replay_ticks=%d missed_inputs=%d "
        "overlap_ticks=%d blink_path_violations=%d"
        % (
            "OK" if aggregate["all_ok"] else "FAIL",
            len(reports),
            total["ticks"],
            total["frames_rendered_and_matched"],
            total["frames"],
            total["replay_ticks"],
            total["missed_inputs"],
            total["alive_overlap_ticks"],
            total["blink_path_violations"],
        )
    )
    print(
        "PASS POLICY: ok means each trajectory matches its own recorded rules; legacy defect-repro profiles: "
        "alive_overlap_ticks=%d blink_path_violations=%d (expected, audited); fixed profiles: "
        "alive_overlap_ticks=%d blink_path_violations=%d (must be 0)"
        % (
            legacy_audit["alive_overlap_ticks"],
            legacy_audit["blink_path_violations"],
            fixed_audit["alive_overlap_ticks"],
            fixed_audit["blink_path_violations"],
        )
    )
    return 0 if aggregate["all_ok"] else 1


def manifest_missed(path: Path):
    try:
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        return manifest.get("counts", {}).get("missed_inputs")
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    sys.exit(main())
