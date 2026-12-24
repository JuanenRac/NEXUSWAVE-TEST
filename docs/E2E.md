# End-to-end tests

Server, SDK, Studio, monitoring service and simulated nodes together. Everything is simulated: **there is no RF**, and no real node program runs. The `station.yml` workflow runs these tests on every push and pull request against the current `main` of NEXUSWAVE-SERVER, NEXUSWAVE-SDK, NEXUSWAVE-STUDIO, NEXUSWAVE-MONITORING and NEXUSWAVE-CORE, and fails if something they need is missing.

## What they check

`tests/test_station_e2e.py`: a mosquitto broker, the server, the simulated station ([STATION.md](STATION.md)) and the monitoring service.

| Flow | Checks |
|---|---|
| Nodes and chain | the five nodes and their last message, the chain statuses with their RDS identity (PI, PS), the messages against the schemas of NEXUSWAVE-CORE |
| Alarms | silence, deviation, lost node and dropped link raise their alarm and clear it |
| Orders | confirmation and permission to switch on, start and stop, refused, not answered and not finished |

`tests/test_station_flows.py`: the server with sign-in required, its simulated chain and simulated updates, used through the Python client of the SDK. No broker.

| Flow | Checks |
|---|---|
| Sign-in and roles | nothing is read without signing in, sign-out ends the session, what each of the four roles may do, second factor and single-use recovery code |
| Alarms | raised, acknowledged by an operator (not by an observer), cleared, written in the history and the audit log |
| Event channel | refused without sign-in, sends the node list at once and after each message, closes after sign-out |
| Redundancy | main and backup legs of the simulated chain: manual selection, release, unlock, events, audit log, unknown chain or leg |
| RDS | the simulated chain carries the PI and PS |
| Update package | unsigned, altered or wrongly signed packages are never planned; a check installs nothing; apply and roll back in the simulator |
| Studio | the built Studio is served by the HTTPS front, and the API and the event channel work through it |

`tests/test_station_broker.py`: a mosquitto broker with accounts, the access list of the deployment guide of the server and TLS with a certificate made for the run. It checks that the right account and authority connect, that the others are refused and that a node cannot speak in the name of another. It needs `mosquitto_passwd` and `openssl`.

## Not covered

- The screens of Studio in a browser.
- An automatic switch of the redundancy (the simulated link is lost 60 seconds after the server starts) and the locks.
- A correctly signed uploaded package: the key of the update simulator never leaves the server.
- The 30 seconds after which a silent node is marked offline.
- The real node programs.

## Running them

```bash
# in NEXUSWAVE-SERVER and NEXUSWAVE-STUDIO: npm ci && npm run build
export NEXUSWAVE_SERVER_DIR=../NEXUSWAVE-SERVER NEXUSWAVE_SDK_DIR=../NEXUSWAVE-SDK
export NEXUSWAVE_STUDIO_DIR=../NEXUSWAVE-STUDIO NEXUSWAVE_MONITORING_DIR=../NEXUSWAVE-MONITORING
export NEXUSWAVE_CORE_DIR=../NEXUSWAVE-CORE
pip install "paho-mqtt>=2.1,<3" jsonschema
python -m unittest discover -s tests -p "test_station*.py" -v
```

The station tests also need the program `mosquitto`, and the Studio test `openssl`. What is missing makes the tests skip, unless `NEXUSWAVE_REQUIRE_E2E=1`. The alarm tests of the station give the monitoring service the second of the scenario as its clock. The front listens for the server on `127.0.0.2`, which Linux and Windows accept and macOS does not by default.
