#!/usr/bin/env bash
# Prints three heartbeats of a simulated node.
PYTHONPATH="$(dirname "$0")/../src" python3 -m nexuswave_test --node-id sim-1 --count 3
