"""NEXUSWAVE-TEST - command line of the simulator.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import json

from nexuswave_test.chain import SCENARIOS, run_chain
from nexuswave_test.simulator import heartbeat


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave-test", description="Print messages of a simulated node.")
    parser.add_argument("--node-id", default="sim-1")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS),
                        help="run a deterministic chain scenario and print its report")
    parser.add_argument("--list-scenarios", action="store_true", help="print the names of the scenarios")
    args = parser.parse_args(argv)
    if args.list_scenarios:
        for name in sorted(SCENARIOS):
            print(name)
        return 0
    if args.scenario:
        print(json.dumps(run_chain(SCENARIOS[args.scenario]), indent=2))
        return 0
    for sequence in range(args.count):
        print(json.dumps(heartbeat(args.node_id, sequence)))
    return 0
