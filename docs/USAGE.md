# Usage

`python -m nexuswave_test --node-id sim-1 --count 3` prints messages of a simulated node, one JSON per line. The messages are marked `simulated`: they are never evidence of real hardware.

`python -m nexuswave_test --list-scenarios` prints the names of the simulated chain scenarios and `--scenario NAME` prints the JSON report of one (AUDIO-DSP, MPX and RDS stages with injected faults). The same scenario always gives the same report; nothing in it is measured.
