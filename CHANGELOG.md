# Changelog

## [Unreleased]

- Shared project tool: `ctest` runs with `--no-tests=error`, so a test build that registers no test fails instead of passing.
- The changelog is no longer merged with `merge=union`, which left entries repeated or in the wrong section.
- README (eight languages): the number of automated tests is up to date.
- CI: GitHub Actions builds and tests only this repository, on pushes to `main` and on pull requests; the contract test against NEXUSWAVE-CORE and the run against the current NEXUSWAVE-SERVER are made on a development machine.

## [0.0.3] - Simulated station and end to end tests

- CodeQL workflow: newer pinned version of the CodeQL action.
- README (eight languages): the number of automated tests is the one the CI runs.
- The simulated station can sign in to its broker and use TLS (`NEXUSWAVE_MQTT_USERNAME`, `NEXUSWAVE_MQTT_PASSWORD` or `NEXUSWAVE_MQTT_PASSWORD_FILE`, `NEXUSWAVE_MQTT_CA_FILE`); without them it connects as before. End-to-end tests of accounts, access list and TLS with a real broker and the current server.
- The project manifest and the texts of the README files (eight languages) describe what the repository does today in place of calling it a skeleton.
- README (eight languages): the quick facts give the number of automated tests. The list of repositories includes NEXUSWAVE-IOS.
- Fixed: the test of the roles was stopped by the limit of failed attempts of the current server; it now switches that limit off for itself.
- End-to-end tests through the Python client of the SDK (`tests/test_station_flows.py`): sign-in and roles, second factor, alarms, event channel, main and backup chain, update packages and Studio behind the HTTPS front of the server; the station test also checks the RDS identity of the chain. `docs/E2E.md` lists what is and is not covered. Simulation only.
- New simulated station (`python -m nexuswave_test.station`, `docs/STATION.md`): audio processor, IP to MPX, RDS, monitor and transmitter control nodes that speak the MQTT contract, with seeded fault scenarios (node loss, silence, deviation, link drop, order refused and order not answered). It only prints unless given a broker of the same computer, and the simulated transmitter accepts no start without `--remote-control`. No RF exists.
- End-to-end tests of the station with a broker and the current NEXUSWAVE-SERVER, NEXUSWAVE-MONITORING and NEXUSWAVE-CORE (`.github/workflows/station.yml`). Simulation only.
- New `python -m nexuswave_test.drive`: sends the heartbeats of simulated nodes to a running NEXUSWAVE-SERVER, so that the server and its clients can be tried without hardware. The ingest token comes from the environment and is only sent over HTTPS or to the same computer. Tested against a stand-in and, in CI, against the current server.
- Fixed: the simulated chain accepted impossible faults and latencies (a loss probability over 1, negative or non-finite numbers) and reported values that meant nothing.
- Documentation of architecture, installation, configuration, security and tests (`docs/`).
- Black-box acceptance of the roles, accounts, audit log and update switches of NEXUSWAVE-SERVER (`tests/test_server_acceptance.py`, `docs/ACCEPTANCE.md`), run in CI against the current `main` of the server.
- Screenshots in the eight READMEs, taken from the running software (`docs/screenshots/`); the captions say where the data comes from. The `Screenshots` workflow of NEXUSWAVE-DOCS takes them again.

### Changed

- Project manifest: `evidence` is now `simulator`, from `tests/test_simulator.py` and `tests/test_chain.py` (the simulator and the simulated chain). The maturity does not change; nothing has run on hardware.
- CI checks out the current main of NEXUSWAVE-CORE and names it in `NEXUSWAVE_CORE_DIR`, so the contract test of the simulator runs there instead of being skipped.

## [0.0.2] - First release

- Manual build workflow (`.github/workflows/package-build.yml`): the Python wheel and nexuswave-test-<version>.tgz (vectors, LICENSE), with `SHA256SUMS`, a build manifest and a build-provenance attestation. It signs and publishes nothing.

- README (eight languages) and `docs/USAGE.md`: state the simulated chain scenarios and their command line options.
- Tests of the `python -m nexuswave_test` entry point and of the default output of the command line (one heartbeat of `sim-1`, `--count` and `--node-id`, zero prints nothing); coverage of the package goes from 98% to 100%.
- Fixed: a scenario with a negative number of packets gave an infinite minimum latency and a negative zero loss ratio; it is now rejected with a clear `ValueError`.
- Tests of the limits and the contract of the simulator: heartbeat fields, test tone boundaries, report invariants, fault limits (loss, jitter, drift, limiter), independence of the random draws and the command line options.
- Simulated chain AUDIO-DSP -> MPX -> RDS (`nexuswave_test.chain`) with a fixed latency per stage and faults that can be injected: random or explicit RTP packet loss, network jitter, receiver clock drift and an active peak limiter. Simulation only: nothing here has been measured on hardware.
- Seven deterministic scenarios with a fixed seed (clean, packet-loss, burst-loss, clock-drift, limiter, jitter, everything); the same seed always gives the same report.
- `--scenario NAME` and `--list-scenarios` in the command line print the JSON report of a scenario.
- 21 new tests: counts and latency of a clean chain, determinism per seed, exact burst loss, total loss, zero packets, linear and negative clock drift, limiter holding the peak or not acting, jitter and reordering, all faults at once, command line.
- The project manifest states its level of evidence (`evidence`: `none`, nothing has been shown to work on a bench or in use) and whether the repository depends on hardware (`hardware_bound`: `false`).

### Changed

- The banner has the same composition as in the sister ecosystem: the emblem on the left, the name, the group and the technologies.
- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- The shared validator requires `evidence` and `hardware_bound` in the project manifest.
- The workflows use the newer pinned versions of the actions they call.

## [0.0.1]

- Repository skeleton: manifest, documentation in eight languages, shared checks and CI.
- Simulators, conformance vectors and test benches: first minimal structure with its tests.
