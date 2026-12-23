#!/usr/bin/env python
"""Record one real cross-process match: 1 server process + 2 client processes."""

from __future__ import annotations

import argparse
import copy
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from crosswire import rules as rules_mod  # noqa: E402
from crosswire.server import run_match  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(description="Record one Crosswire Arena match over loopback TCP")
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--game-version", default=rules_mod.DEFAULT_VERSION, choices=sorted(rules_mod.RULESETS))
    parser.add_argument("--scenario", default="ranked-duel")
    parser.add_argument("--out-root", default=str(ROOT / "data" / "trajectories"))
    parser.add_argument("--project-root", default=str(ROOT))
    parser.add_argument("--bot1-name", default="ALPHA-01")
    parser.add_argument("--bot2-name", default="BRAVO-01")
    parser.add_argument("--bot1-strategy", default="chaser", choices=("chaser", "straight"))
    parser.add_argument("--bot2-strategy", default="chaser", choices=("chaser", "straight"))
    parser.add_argument("--input-timeout-ms", type=int, default=400)
    parser.add_argument("--accept-timeout-s", type=float, default=30.0)
    parser.add_argument("--server-timeout-s", type=float, default=240.0)
    parser.add_argument("--client-timeout-s", type=float, default=30.0)
    # Test-only scenario overrides; they are written into the rules snapshot so
    # the trajectory remains self-describing and its rules_hash stays truthful.
    parser.add_argument("--max-ticks", type=int, default=None)
    parser.add_argument("--round-max-ticks", type=int, default=None)
    parser.add_argument("--max-rounds", type=int, default=None)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    rules = copy.deepcopy(rules_mod.RULESETS[args.game_version])
    if args.max_ticks is not None:
        rules["match"]["max_ticks"] = args.max_ticks
    if args.round_max_ticks is not None:
        rules["match"]["round_max_ticks"] = args.round_max_ticks
    if args.max_rounds is not None:
        rules["match"]["max_rounds"] = args.max_rounds

    outdir = Path(args.out_root) / args.match_id
    if outdir.exists():
        print("ERROR: output directory already exists: %s" % (outdir,), file=sys.stderr)
        return 2

    names = {"1": args.bot1_name, "2": args.bot2_name}
    strategies = {"1": args.bot1_strategy, "2": args.bot2_strategy}

    listen_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listen_sock.bind(("127.0.0.1", 0))
    listen_sock.listen(4)
    port = listen_sock.getsockname()[1]

    result = {}
    failure = {}

    def serve():
        try:
            result["manifest"] = run_match(
                listen_sock,
                rules,
                args.match_id,
                args.seed,
                args.out_root,
                args.scenario,
                names,
                strategies,
                input_timeout_ms=args.input_timeout_ms,
                accept_timeout_s=args.accept_timeout_s,
                project_root=Path(args.project_root),
                log=lambda text: print(text, flush=True),
            )
        except BaseException as exc:  # noqa: BLE001 - reported to the caller
            import traceback

            traceback.print_exc()
            failure["error"] = repr(exc)

    server = threading.Thread(target=serve, name="crosswire-server", daemon=True)
    server.start()

    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    procs = []
    for slot in (1, 2):
        cmd = [
            sys.executable,
            "-m",
            "crosswire.client",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--slot",
            str(slot),
            "--name",
            names[str(slot)],
            "--strategy",
            strategies[str(slot)],
            "--seed",
            str(args.seed),
        ]
        procs.append(
            subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        )

    server.join(timeout=args.server_timeout_s)
    if server.is_alive():
        for proc in procs:
            proc.kill()
        print("ERROR: server did not finish within %.1f s" % (args.server_timeout_s,), file=sys.stderr)
        return 3

    outputs = []
    for proc in procs:
        try:
            out, _ = proc.communicate(timeout=args.client_timeout_s)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
        outputs.append((proc.returncode, (out or "").strip()))
    for code, out in outputs:
        print("CLIENT_EXIT %s %s" % (code, out), flush=True)

    try:
        listen_sock.close()
    except OSError:
        pass

    if "error" in failure:
        print("ERROR: %s" % (failure["error"],), file=sys.stderr)
        return 1
    manifest = result.get("manifest")
    if manifest is None:
        print("ERROR: server returned no manifest", file=sys.stderr)
        return 1
    result_line = manifest["result"]
    print(
        "RECORDED match=%s ticks=%d frames=%d wall_ms=%.1f winner=%s end_reason=%s missed_inputs=%d"
        % (
            args.match_id,
            result_line["ticks"],
            manifest["counts"]["frames"],
            result_line["wall_duration_ms"],
            result_line["winner"],
            result_line["end_reason"],
            manifest["network"]["missed_inputs"],
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
