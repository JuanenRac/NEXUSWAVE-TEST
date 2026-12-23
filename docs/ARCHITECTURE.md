# Architecture

| Part | What it does |
|---|---|
| `simulator` | builds the heartbeat message of a simulated node and test tones |
| `chain` | a model of the chain AUDIO-DSP, MPX, RDS with fixed latencies and faults that are injected |
| `drive` | sends the heartbeats of simulated nodes to a running server |
| `station` | five simulated nodes and their seeded faults, without I/O |
| `station_mqtt` | carries the station over MQTT, one connection per node |
| `cli` | prints messages and scenario reports |
| `tests/test_server*.py` | acceptance of a built NEXUSWAVE-SERVER, from outside, over HTTP |

The model of the chain does not run the code of NEXUSWAVE-AUDIO-DSP and does not measure it: its latencies are the ones the scenario declares.
