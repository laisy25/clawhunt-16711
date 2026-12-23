"""Crosswire Arena bot client.

Runs as its own OS process, connects to the authoritative server over TCP and
answers every state with the input for the next tick.  It never sees hidden
state or the other client's input.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys

from .bots import make_bot


class LineReader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def read(self):
        while b"\n" not in self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))


def send_line(sock, obj):
    data = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    sock.sendall(data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Crosswire Arena bot client")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--slot", type=int, required=True, choices=(1, 2))
    parser.add_argument("--name", default=None)
    parser.add_argument("--strategy", default="chaser")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--connect-timeout", type=float, default=15.0)
    args = parser.parse_args(argv)

    name = args.name or ("PLAYER-%d" % args.slot)
    sock = socket.create_connection((args.host, args.port), timeout=args.connect_timeout)
    sock.settimeout(None)
    reader = LineReader(sock)
    send_line(sock, {"type": "join", "slot": args.slot, "name": name, "strategy": args.strategy})

    bot = None
    sent = 0
    result = None
    while True:
        msg = reader.read()
        if msg is None:
            break
        kind = msg.get("type")
        if kind == "welcome":
            bot = make_bot(args.strategy, args.slot, args.seed, msg["rules"])
        elif kind == "state":
            state = msg["state"]
            if state.get("finished"):
                result = {
                    "winner": state.get("winner"),
                    "end_reason": state.get("end_reason"),
                    "ticks": state.get("tick"),
                }
                break
            if bot is None:
                raise RuntimeError("received state before welcome")
            send_line(sock, {"type": "input", "tick": state["tick"] + 1, "input": bot.choose(state)})
            sent += 1
        elif kind == "end":
            result = msg
            break
    try:
        sock.close()
    except OSError:
        pass
    print(
        json.dumps(
            {
                "slot": args.slot,
                "name": name,
                "strategy": args.strategy,
                "inputs_sent": sent,
                "result": result,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
