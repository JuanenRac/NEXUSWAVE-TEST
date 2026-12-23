# Simulated station

Five simulated nodes that speak the NEXUSWAVE contract, so that the server, the monitoring service and the clients can be tried without any equipment. Every value is made up. **There is no RF**: "transmitting" is a flag inside the simulator.

| Node | What it publishes |
|---|---|
| `sim-audio` (audio processor) | heartbeat, chain status, `audio.source.status` |
| `sim-ip-mpx` (audio over IP to MPX) | heartbeat, chain status with RTP counters |
| `sim-rds` | heartbeat, `rds.metadata.update` |
| `sim-monitor` | heartbeat, `audio.mpx.status` telemetry (level, deviation, pilot, RDS) |
| `sim-tx` (transmitter control) | heartbeat, `node.health.report`; answers `node.command` with `node.command.result` |

Envelope messages go to `nexuswave/<node>/<type with / for .>`, the chain status to `nexuswave/<node>/chain` (retained), and orders arrive on `nexuswave/<node>/node/command`. No audio is streamed: the IP link is represented by its counters and its effect on the level.

## Running it

```bash
python -m nexuswave_test.station --scenario silence --seconds 10      # print the messages, nothing is sent
pip install -e .[station]                                             # adds the MQTT library
python -m nexuswave_test.station --scenario silence --mqtt mqtt://127.0.0.1:1883
```

The broker must be on the same computer as the station: a made-up station must not reach a broker that real equipment uses. Start NEXUSWAVE-SERVER with `NEXUSWAVE_MQTT_URL` set to that broker. The server marks a chain status that arrived over MQTT as not simulated: the `sim-` names are what tells these nodes apart.

The transmitter node refuses `transmitter.start` (`remote_control_off`) unless the station is started with `--remote-control`, and the server refuses it without `"confirm": true`. No scenario sends an order.

## Scenarios

The seed (`--seed`, 1 by default) fixes when the fault starts and how long it lasts, and every value. The same scenario and seed give the same station; message times are those of the run.

| Scenario | Fault | Expected on the server |
|---|---|---|
| `clean` | none | five nodes, two in the chain, no alarm |
| `node-loss` | `sim-monitor` is off and comes back freshly started | `telemetry_lost`, then cleared |
| `silence` | the audio source is silent | `level_silence`, then cleared |
| `deviation` | the composite deviates 82 kHz | `deviation_high`, then cleared |
| `link-drop` | `sim-ip-mpx` loses its network | it leaves the chain, `level_silence`; back with lost RTP packets |
| `order-nack` | an interlock of the transmitter is open | a confirmed start ends `rejected` (`refused`) |
| `order-timeout` | the transmitter node does not answer orders | the order ends `timed_out` (`no_answer`) |

Alarms are raised by NEXUSWAVE-MONITORING from the telemetry of `sim-monitor`; the station raises none by itself.

## End-to-end tests

`tests/test_station_e2e.py` starts a mosquitto broker and a built NEXUSWAVE-SERVER, runs the station and the monitoring service, and checks the node list, the chain, the alarms and the orders. The `station.yml` workflow runs it against the current `main` of NEXUSWAVE-SERVER, NEXUSWAVE-MONITORING and NEXUSWAVE-CORE. To run it by hand, set `NEXUSWAVE_SERVER_DIR`, `NEXUSWAVE_MONITORING_DIR` and optionally `NEXUSWAVE_CORE_DIR` (needs `jsonschema`); what is missing makes the tests skip.

The alarm tests give the monitoring service the second of the scenario as its clock. Not covered: the 30 seconds after which the server marks a silent node as offline, and any behaviour of the real node programs, which this station imitates and does not run.
