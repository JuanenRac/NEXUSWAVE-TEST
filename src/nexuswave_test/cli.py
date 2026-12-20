"""NEXUSWAVE-TEST - command line of the simulator.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import json

from nexuswave_test.simulator import heartbeat


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave-test", description="Print messages of a simulated node.")
    parser.add_argument("--node-id", default="sim-1")
    parser.add_argument("--count", type=int, default=1)
    args = parser.parse_args(argv)
    for sequence in range(args.count):
        print(json.dumps(heartbeat(args.node_id, sequence)))
    return 0
