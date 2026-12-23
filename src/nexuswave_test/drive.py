"""NEXUSWAVE-TEST - sends the heartbeats of simulated nodes to a running NEXUSWAVE-SERVER.

It lets the server, Studio and the apps be tried without any node. Every message is marked `simulated`. The ingest token
comes from the environment, is sent only over HTTPS or to the loopback of this computer, and is never printed.

    python -m nexuswave_test.drive sim-1 sim-2 --count 10 --interval 5

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable
from urllib.parse import urlsplit

from nexuswave_test.simulator import heartbeat

TOKEN_VARIABLE = "NEXUSWAVE_INGEST_TOKEN"
DEFAULT_SERVER = "http://127.0.0.1:18190"
NODE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the token to another host: none is followed."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


def check_address(base: str) -> str:
    """The address without its final slash; raises ValueError when the token must not be sent there."""
    parts = urlsplit(base)
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password:
        raise ValueError("the server address is http:// or https://, without credentials")
    if parts.scheme == "http" and host != "localhost":
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback:
            raise ValueError("the token is only sent over HTTPS or to this computer")
    return base.rstrip("/")


def send(base: str, token: str, message: dict[str, Any], timeout: float = 5.0) -> int:
    """Posts one message and returns the HTTP status; raises OSError when the server cannot be reached."""
    request = urllib.request.Request(
        base + "/api/v1/messages", data=json.dumps(message).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as answer:
            return answer.status
    except urllib.error.HTTPError as error:
        error.close()
        return error.code


def drive(base: str, token: str, node_ids: list[str], count: int, interval_s: float = 0.0,
          sleep: Callable[[float], None] = time.sleep) -> tuple[int, int | None]:
    """Sends `count` rounds, one heartbeat per node. Returns the accepted messages and the first other status, if any.

    It stops at the first refusal, so that a wrong token is not tried again and again.
    """
    accepted = 0
    run = time.time_ns()  # keeps the message identifiers of two runs apart
    for round_number in range(count):
        if round_number:
            sleep(interval_s)
        for node_id in node_ids:
            status = send(base, token, heartbeat(node_id, run + round_number))
            if status != 202:
                return accepted, status
            accepted += 1
    return accepted, None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave_test.drive",
                                     description="Send heartbeats of simulated nodes to a server.")
    parser.add_argument("node_ids", nargs="+")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between rounds")
    args = parser.parse_args(argv)
    token = os.environ.get(TOKEN_VARIABLE, "")
    try:
        base = check_address(args.server)
        bad = [node_id for node_id in args.node_ids if NODE_ID.fullmatch(node_id) is None]
        if bad:
            raise ValueError(f"not a node identifier: {bad[0]!r}")
        if args.count < 1 or not math.isfinite(args.interval) or args.interval < 0:
            raise ValueError("the count is 1 or more and the interval is not negative")
        if not (token.isascii() and token.isprintable() and token and " " not in token):
            raise ValueError(f"set {TOKEN_VARIABLE} to the ingest token of the server")
    except ValueError as error:
        print(f"refused: {error}")
        return 2
    try:
        accepted, status = drive(base, token, args.node_ids, args.count, args.interval)
    except OSError:
        print("the server cannot be reached")
        return 2
    print(f"accepted {accepted}")
    if status is not None:
        print(f"refused by the server: {status}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
