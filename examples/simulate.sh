#!/usr/bin/env bash
# NEXUSWAVE-TEST - examples/simulate.sh
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# Prints three heartbeats of a simulated node.
PYTHONPATH="$(dirname "$0")/../src" python3 -m nexuswave_test --node-id sim-1 --count 3
