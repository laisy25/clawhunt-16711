"""Authoritative match server and recorder.

One process hosts the authoritative 20 Hz simulation and the trajectory
writer; two independent client processes connect over loopback TCP, each with
its own connection, and only ever see the public state.  The server is the
single writer of the trajectory directory.
"""

from __future__ import annotations

import datetime
import json
import queue
import socket
import threading
import time
from pathlib import Path

from .recorder import TrajectoryWriter, utc_now
from .sim import EMPTY_INPUT, initial_state, normalize_input, step


def _utc_now() -> str:
    return utc_now()


class ClientConn:
    def __init__(self, sock, addr):
        self.sock = sock
        self.addr = addr
        self.slot = None
        self.name = None
        self.strategy = None
        self.join_utc = None
        self.send_lock = threading.Lock()
        self.inbox = queue.Queue()
        self.reader = threading.Thread(target=self._read_loop, daemon=True)
        self.reader.start()

    def _read_loop(self):
        buf = b""
        try:
            while True:
                chunk = self.sock.recv(65536)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        self.inbox.put(json.loads(line.decode("utf-8")))
                    except (ValueError, UnicodeDecodeError):
                        continue
        except OSError:
            pass
        finally:
            self.inbox.put({"type": "_closed"})

    def send(self, obj) -> bool:
        data = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with self.send_lock:
                self.sock.sendall(data)
            return True
        except OSError:
            return False

    def wait_for(self, predicate, deadline):
        """Return the first queued message matching `predicate` before deadline."""
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                msg = self.inbox.get(timeout=remaining)
            except queue.Empty:
                return None
            if msg.get("type") == "_closed":
                return None
            if predicate(msg):
                return msg

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def run_match(
    listen_sock,
    rules,
    match_id,
    seed,
    out_root,
    scenario,
    names,
    strategies,
    input_timeout_ms=400,
    accept_timeout_s=30.0,
    project_root=None,
    log=print,
):
    """Accept two clients, play one match, write one trajectory directory."""
    listen_sock.settimeout(accept_timeout_s)
    conns = {}
    for _ in range(2):
        try:
            sock, addr = listen_sock.accept()
        except socket.timeout:
            raise RuntimeError("timed out waiting for two client connections")
        sock.settimeout(None)
        conn = ClientConn(sock, addr)
        msg = conn.wait_for(lambda m: m.get("type") == "join", time.monotonic() + 5.0)
        if msg is None:
            conn.close()
            raise RuntimeError("a client connected but sent no join message")
        slot = int(msg.get("slot", 0))
        if slot not in (1, 2) or slot in conns:
            conn.close()
            raise RuntimeError("bad or duplicate slot in join: %r" % (slot,))
        conn.slot = slot
        conn.name = str(msg.get("name", names[str(slot)]))
        conn.strategy = str(msg.get("strategy", strategies[str(slot)]))
        conn.join_utc = _utc_now()
        conns[slot] = conn
        log("JOIN slot=%d name=%s strategy=%s remote=%s:%d" % (slot, conn.name, conn.strategy, addr[0], addr[1]))

    port = int(listen_sock.getsockname()[1])
    outdir = Path(out_root) / match_id
    writer = TrajectoryWriter(
        outdir,
        rules,
        match_id,
        seed,
        scenario,
        names,
        strategies,
        project_root=project_root,
    )

    events0 = []
    for slot in (1, 2):
        conn = conns[slot]
        events0.append(
            {
                "tick": 0,
                "type": "client_join",
                "slot": slot,
                "name": conn.name,
                "strategy": conn.strategy,
                "remote": "%s:%d" % (conn.addr[0], conn.addr[1]),
            }
        )
    events0.append(
        {
            "tick": 0,
            "type": "server_match_start",
            "match_id": match_id,
            "seed": seed,
            "rules_version": rules["version"],
            "tick_rate_hz": rules["tick_rate_hz"],
            "input_timeout_ms": input_timeout_ms,
        }
    )
    events0.append({"tick": 0, "type": "round_start", "round": 1})

    for slot in (1, 2):
        conns[slot].send(
            {
                "type": "welcome",
                "slot": slot,
                "match_id": match_id,
                "seed": seed,
                "rules": rules,
                "input_lead_ticks": 0,
            }
        )

    state = initial_state(rules)
    writer.add_initial(state, events=events0)
    rate = rules["tick_rate_hz"]
    period = 1.0 / float(rate)
    start = time.monotonic()
    packets = {"1": 0, "2": 0}
    missed_by_slot = {"1": 0, "2": 0}
    tick = 0
    log("MATCH %s start: version=%s seed=%d rate=%dHz port=%d" % (match_id, rules["version"], seed, rate, port))

    finished = False
    while not finished:
        tick += 1
        target = start + (tick - 1) * period
        delay = target - time.monotonic()
        if delay > 0:
            time.sleep(delay)

        for slot in (1, 2):
            conns[slot].send({"type": "state", "tick": state["tick"], "state": state})

        deadline = time.monotonic() + input_timeout_ms / 1000.0
        inputs = {"1": dict(EMPTY_INPUT), "2": dict(EMPTY_INPUT)}
        received = {"1": False, "2": False}
        arrival = {"1": None, "2": None}
        for slot in (1, 2):
            msg = conns[slot].wait_for(
                lambda m, want=tick: m.get("type") == "input" and m.get("tick") == want,
                deadline,
            )
            key = str(slot)
            if msg is None:
                missed_by_slot[key] += 1
                writer.add_event(
                    {
                        "tick": tick,
                        "type": "missed_input",
                        "slot": slot,
                        "wait_ms": input_timeout_ms,
                    }
                )
                continue
            arrival[key] = round((time.monotonic() - start) * 1000.0, 3)
            inputs[key] = normalize_input(msg.get("input"))
            received[key] = True
            packets[key] += 1

        state, sim_events = step(state, inputs, rules)
        writer.add_tick(state, inputs, received, arrival, sim_events)
        finished = bool(state["finished"])

    # Hand the final state to both clients, then close the match.
    for slot in (1, 2):
        conns[slot].send({"type": "state", "tick": state["tick"], "state": state})
        conns[slot].send(
            {
                "type": "end",
                "winner": state["winner"],
                "scores": {"1": state["players"][0]["score"], "2": state["players"][1]["score"]},
                "end_reason": state["end_reason"],
                "ticks": state["tick"],
            }
        )
    time.sleep(0.05)
    wall_duration_ms = (time.monotonic() - start) * 1000.0
    for slot in (1, 2):
        conns[slot].close()

    total_missed = missed_by_slot["1"] + missed_by_slot["2"]
    network = {
        "protocol": "ndjson-over-tcp",
        "bind_host": "127.0.0.1",
        "port": port,
        "transport": "loopback TCP, two independent client processes, one connection per player",
        "pacing": "at each 50 ms tick boundary the server sends state[t-1]; the input for tick t is due within input_timeout_ms",
        "input_lead_ticks": 0,
        "input_timeout_ms": input_timeout_ms,
        "tick_rate_hz": rate,
        "clients": [
            {
                "slot": slot,
                "name": conns[slot].name,
                "strategy": conns[slot].strategy,
                "remote": "%s:%d" % (conns[slot].addr[0], conns[slot].addr[1]),
                "join_utc": conns[slot].join_utc,
                "input_packets": packets[str(slot)],
                "missed_inputs": missed_by_slot[str(slot)],
            }
            for slot in (1, 2)
        ],
        "missed_inputs": total_missed,
        "match_started_utc": writer.created_utc,
        "match_ended_utc": _utc_now(),
    }
    manifest = writer.finalize(network, wall_duration_ms)
    result = manifest["result"]
    log(
        "MATCH %s done: ticks=%d rounds=%d winner=%s scores=%s end_reason=%s wall_ms=%.1f frames=%d blinks=%d missed=%d"
        % (
            match_id,
            result["ticks"],
            result["rounds"],
            result["winner"],
            result["scores"],
            result["end_reason"],
            result["wall_duration_ms"],
            manifest["counts"]["frames"],
            manifest["counts"]["blink_events"],
            manifest["counts"]["missed_inputs"],
        )
    )
    return manifest
