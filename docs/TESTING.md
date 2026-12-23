# Tests

```bash
python -m unittest discover -s tests
```

| File | What it checks |
|---|---|
| `test_simulator.py`, `test_entry_point.py` | messages, test tones, command line |
| `test_chain.py`, `test_limits.py`, `test_negative_packets.py` | scenarios, faults, limits of the model |
| `test_chain_faults.py` | faults and latencies that are refused |
| `test_drive.py` | the sender against a stand-in server on the loopback |
| `test_station.py` | scenarios, faults, orders and the RF rule of the simulated station |
| `test_station_e2e.py` | the station with a broker and the server, see [STATION.md](STATION.md) |
| `test_server_acceptance.py`, `test_server_drive.py` | a built server, see [ACCEPTANCE.md](ACCEPTANCE.md) |

No test needs hardware. No bench has been run, see [NODE_BENCH.md](NODE_BENCH.md).
