# Configuration

There is no configuration file.

| Environment variable | Used by | Meaning |
|---|---|---|
| `NEXUSWAVE_INGEST_TOKEN` | `nexuswave_test.drive` | the token of the server that accepts messages |
| `NEXUSWAVE_SERVER_DIR` | the tests | folder of a built server; without it those tests are skipped |

A scenario of the chain is a `Scenario` object: `seed`, `packets`, `tone_hz`, `latencies`, `faults` and `rds_period_packets`. Latencies, jitter, amplitude and limiter threshold are finite and not negative, the loss probability is from 0 to 1 and the clock drift is finite; anything else raises `ValueError`.
