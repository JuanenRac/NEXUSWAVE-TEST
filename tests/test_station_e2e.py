"""NEXUSWAVE-TEST - end to end: the simulated station, a real broker, a built NEXUSWAVE-SERVER and NEXUSWAVE-MONITORING.

Needs NEXUSWAVE_SERVER_DIR (built with `npm ci && npm run build`), NEXUSWAVE_MONITORING_DIR (a checkout), the program
`mosquitto` and the library `paho-mqtt`. With NEXUSWAVE_CORE_DIR and `jsonschema`, the messages are also checked against
the schemas of NEXUSWAVE-CORE. Without them the tests are skipped, unless NEXUSWAVE_REQUIRE_E2E=1 (CI), which makes what
is missing an error. No RF exists here: everything is simulated.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import importlib.util
import json
import os
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nexuswave_test import station as st
from nexuswave_test.station_mqtt import Client, StationLink

SERVER_DIR = os.environ.get("NEXUSWAVE_SERVER_DIR", "")
MONITORING_DIR = os.environ.get("NEXUSWAVE_MONITORING_DIR", "")
CORE_DIR = os.environ.get("NEXUSWAVE_CORE_DIR", "")
REQUIRED = os.environ.get("NEXUSWAVE_REQUIRE_E2E") == "1"
MISSING = [name for name, there in (
    ("NEXUSWAVE_SERVER_DIR", SERVER_DIR), ("NEXUSWAVE_MONITORING_DIR", MONITORING_DIR),
    ("mosquitto", shutil.which("mosquitto")), ("paho-mqtt", importlib.util.find_spec("paho")),
    *((("NEXUSWAVE_CORE_DIR", CORE_DIR), ("jsonschema", importlib.util.find_spec("jsonschema"))) if REQUIRED else ()),
) if not there]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def until(what: str, check: Callable[[], Any], timeout: float = 15.0) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out waiting for {what}")
        time.sleep(0.05)


@unittest.skipIf(MISSING and not REQUIRED, "skipped, missing: " + ", ".join(MISSING))
class StationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.assertEqual(MISSING, [], "the end-to-end tests are required here")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        broker_port, port = free_port(), free_port()
        config = Path(folder.name) / "mosquitto.conf"
        config.write_text(f"listener {broker_port} 127.0.0.1\nallow_anonymous true\n", encoding="utf-8")
        self.spawn([shutil.which("mosquitto") or "mosquitto", "-c", str(config)])
        self.broker = f"mqtt://127.0.0.1:{broker_port}"
        until("the broker", lambda: self.listens(broker_port))
        self.url = f"http://127.0.0.1:{port}"
        self.ingest, self.admin = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("NEXUSWAVE_") and key != "STATE_DIRECTORY"}
        env.update(NEXUSWAVE_PORT=str(port), NEXUSWAVE_INGEST_TOKEN=self.ingest, NEXUSWAVE_ADMIN_TOKEN=self.admin,
                   NEXUSWAVE_MQTT_URL=self.broker, NEXUSWAVE_COMMAND_ACK_MS="3000", NEXUSWAVE_CHAIN_STALE_MS="3000")
        self.spawn([shutil.which("node") or "node", "dist/server.mjs"], cwd=Path(SERVER_DIR).resolve(), env=env)
        until("the server and its broker link", self.connected_to_broker, 30)

    def spawn(self, command: list[str], **options: Any) -> None:
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)

    def listens(self, port: int) -> bool:
        with socket.socket() as probe:
            return probe.connect_ex(("127.0.0.1", port)) == 0

    def connected_to_broker(self) -> bool:
        try:
            return self.call("GET", "/api/v1/system")[1]["health"]["mqtt"] == "connected"
        except OSError:
            return False

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        request = Request(self.url + path, method=method, data=None if body is None else json.dumps(body).encode(),
                          headers={"content-type": "application/json", "authorization": f"Bearer {self.admin}"})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as refusal:
            with refusal:
                return refusal.code, json.load(refusal)

    def station(self, name: str, seed: int = 1, remote_control: bool = False) -> StationLink:
        link = StationLink(st.Station(st.scenario(name, seed), remote_control), self.broker)
        self.addCleanup(link.close)
        return link

    def chain(self) -> dict[str, dict[str, Any]]:
        return {node["node_id"]: node for node in self.call("GET", "/api/v1/chain")[1]["nodes"]}

    def alarms(self) -> set[tuple[str, str]]:
        return {(a["node_id"], a["code"]) for a in self.call("GET", "/api/v1/alarms")[1]["active"]}

    def monitored(self, link: StationLink) -> dict[int, set[tuple[str, str]]]:
        """Runs the whole scenario with the monitoring service; the alarms the server holds after every second.

        The telemetry goes through the broker and the alarms reach the server over HTTP, as `serve` sends them. The
        service takes the second of the scenario as its clock, so that the delays of its rules pass at once.
        """
        sys.path.insert(0, str(Path(MONITORING_DIR).resolve() / "src"))
        from nexuswave_monitoring.link import ServerLink
        from nexuswave_monitoring.service import MonitorService, load_service_config

        service = MonitorService(load_service_config())
        server = ServerLink(self.url, self.ingest)
        observer = Client(self.broker, ("nexuswave/+/audio/mpx/status",))
        self.addCleanup(observer.close)
        seen: dict[int, set[tuple[str, str]]] = {}
        for t in range(link.station.plan.duration_s):
            for message in link.tick(t):
                if not message.topic.endswith("/audio/mpx/status"):
                    continue
                try:
                    _topic, data = observer.inbox.get(timeout=10)
                except queue.Empty:
                    self.fail("the telemetry did not come through the broker")
                self.assertEqual(data.decode(), message.payload)
                service.telemetry(json.loads(data), t)
            service.tick(t)
            while service.pending:
                self.assertTrue(server.deliver(service.pending.popleft()), "the server refused an alarm")
            seen[t] = self.alarms()
        self.assertEqual(service.rejected, 0)
        return seen

    def alarm_of(self, name: str, code: str, node: str = st.MONITOR) -> None:
        """The scenario raises exactly this alarm while its fault holds and the alarm clears afterwards."""
        link = self.station(name)
        (fault,) = link.station.plan.faults
        seen = self.monitored(link)
        raised = [t for t, alarms in seen.items() if (node, code) in alarms]
        self.assertTrue(raised, f"{code} was never raised")
        self.assertGreaterEqual(raised[0], fault.start_s)
        self.assertLess(raised[0], fault.end_s)
        self.assertEqual(set().union(*seen.values()), {(node, code)})
        self.assertEqual(seen[link.station.plan.duration_s - 1], set())
        self.assertFalse(link.station.transmitter.rf_on)

    def test_a_clean_station_is_taken_whole_and_raises_nothing(self) -> None:
        link = self.station("clean")
        published = link.tick(0)
        last = {st.AUDIO: "audio.source.status", st.IP_MPX: "state.heartbeat", st.RDS: "rds.metadata.update",
                st.MONITOR: "audio.mpx.status", st.TRANSMITTER: "node.health.report"}

        def listed() -> bool:
            nodes = self.call("GET", "/api/v1/nodes")[1]["nodes"]
            return {n["node_id"]: n["last_message"] for n in nodes if n["online"]} == last

        until("every node and its last message", listed)
        until("both chain statuses", lambda: set(self.chain()) == {st.AUDIO, st.IP_MPX})
        self.assertEqual({(node["rds"]["pi"], node["rds"]["ps"]) for node in self.chain().values()}, {(st.PI, st.PS)})
        self.check_schemas(published)
        seen = self.monitored(self.station("clean", 2))
        self.assertEqual(set().union(*seen.values()), set())

    def check_schemas(self, messages: list[st.Message]) -> None:
        if not CORE_DIR or importlib.util.find_spec("jsonschema") is None:
            return
        import jsonschema

        folder = Path(CORE_DIR) / "src" / "nexuswave_core" / "schemas"
        schema = {name: json.loads((folder / f"{name}.schema.json").read_text(encoding="utf-8"))
                  for name in ("envelope", "telemetry", "health")}
        payloads = {"audio.mpx.status": "telemetry", "node.health.report": "health"}
        checked = set()
        for message in messages:
            if message.topic.endswith("/chain"):
                continue
            body = json.loads(message.payload)
            jsonschema.validate(body, schema["envelope"])
            name = payloads.get(body["msg_type"])
            if name:
                jsonschema.validate(body["payload"], schema[name])
                checked.add(name)
        self.assertEqual(checked, set(payloads.values()))

    def test_silence_raises_and_clears_its_alarm(self) -> None:
        self.alarm_of("silence", "level_silence")

    def test_deviation_raises_and_clears_its_alarm(self) -> None:
        self.alarm_of("deviation", "deviation_high")

    def test_a_lost_node_raises_telemetry_lost_until_it_is_back(self) -> None:
        self.alarm_of("node-loss", "telemetry_lost")

    def test_a_dropped_link_is_heard_as_silence(self) -> None:
        self.alarm_of("link-drop", "level_silence")

    def test_a_dropped_link_takes_the_node_out_of_the_chain_and_back_with_losses(self) -> None:
        link = self.station("link-drop")
        (fault,) = link.station.plan.faults
        link.tick(0)
        until("the node in the chain", lambda: st.IP_MPX in self.chain())
        for t in range(1, fault.start_s + 1):
            link.tick(t)

        def only_audio() -> bool:
            link.tick(fault.start_s)  # the others keep publishing while the old status ages
            return set(self.chain()) == {st.AUDIO}

        until("the node to leave the chain", only_audio)
        link.tick(fault.end_s)
        until("the node to come back", lambda: self.chain().get(st.IP_MPX, {}).get("rtp", {}).get("lost", 0) > 0)

    def order(self, link: StationLink, name: str, **extra: Any) -> str:
        status, sent = self.call("POST", f"/api/v1/nodes/{st.TRANSMITTER}/commands", {"name": name, **extra})
        self.assertEqual(status, 202, sent)
        return sent["request_id"]

    def ends_as(self, link: StationLink, request_id: str, status: str) -> dict[str, Any]:
        def found() -> dict[str, Any] | None:
            link.pump()
            for command in self.call("GET", "/api/v1/commands")[1]["commands"]:
                if command["request_id"] == request_id and command["status"] == status:
                    return command
            return None

        return until(f"the order to be {status}", found)

    def test_rf_needs_confirmation_and_the_permission_of_the_node(self) -> None:
        link = self.station("clean")
        link.tick(0)
        status, body = self.call("POST", f"/api/v1/nodes/{st.TRANSMITTER}/commands", {"name": "transmitter.start"})
        self.assertEqual((status, body), (409, {"error": "not_confirmed"}))
        refused = self.ends_as(link, self.order(link, "transmitter.start", confirm=True), "rejected")
        self.assertEqual(refused["reason"], "remote_control_off")
        self.assertFalse(link.station.transmitter.rf_on)

    def test_a_confirmed_start_is_done_and_a_stop_switches_off(self) -> None:
        link = self.station("clean", remote_control=True)
        link.tick(0)
        start = self.order(link, "transmitter.start", confirm=True)
        self.ends_as(link, start, "acknowledged")
        for t in range(1, 5):
            link.tick(t)
        self.ends_as(link, start, "done")
        self.assertTrue(link.station.transmitter.rf_on)
        stop = self.order(link, "transmitter.stop")
        self.ends_as(link, stop, "acknowledged")
        for t in range(5, 10):
            link.tick(t)
        self.ends_as(link, stop, "done")
        self.assertFalse(link.station.transmitter.rf_on)

    def to_fault(self, name: str) -> StationLink:
        link = self.station(name, remote_control=True)
        (fault,) = link.station.plan.faults
        for t in range(fault.start_s + 1):
            link.tick(t)
        return link

    def test_an_open_interlock_is_a_nack(self) -> None:
        link = self.to_fault("order-nack")
        refused = self.ends_as(link, self.order(link, "transmitter.start", confirm=True), "rejected")
        self.assertEqual(refused["reason"], "refused")
        self.assertFalse(link.station.transmitter.rf_on)

    def test_a_silent_node_times_the_order_out(self) -> None:
        link = self.to_fault("order-timeout")
        late = self.ends_as(link, self.order(link, "transmitter.start", confirm=True), "timed_out")
        self.assertEqual(late["reason"], "no_answer")
        self.assertFalse(link.station.transmitter.rf_on)

    def test_an_acknowledged_order_that_never_ends_times_out(self) -> None:
        link = self.station("clean", remote_control=True)
        link.tick(0)
        order = self.order(link, "transmitter.start", confirm=True, timeout_ms=2000)
        self.ends_as(link, order, "acknowledged")
        # The station is not moved on, so the start never finishes.
        self.assertEqual(self.ends_as(link, order, "timed_out")["reason"], "not_finished")


if __name__ == "__main__":
    unittest.main()
