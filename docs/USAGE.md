# Usage

A whole simulated station (five nodes, seeded faults) is described in [STATION.md](STATION.md).

`python -m nexuswave_test --node-id sim-1 --count 3` prints messages of a simulated node, one JSON per line. The messages are marked `simulated`: they are never evidence of real hardware.

`python -m nexuswave_test --list-scenarios` prints the names of the simulated chain scenarios and `--scenario NAME` prints the JSON report of one (AUDIO-DSP, MPX and RDS stages with injected faults). The same scenario always gives the same report; nothing in it is measured.

`python -m nexuswave_test.drive sim-1 sim-2 --count 10 --interval 5` sends heartbeats of simulated nodes to a running server (`--server`, default `http://127.0.0.1:18190`), with the token of `NEXUSWAVE_INGEST_TOKEN`. Exit code 0 when every message is accepted, 1 when the server refuses one, 2 for wrong input or an unreachable server.
