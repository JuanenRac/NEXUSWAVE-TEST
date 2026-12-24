"""NEXUSWAVE-TEST - the simulated station: seeded scenarios, faults, orders and the RF rule, without a broker.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nexuswave_test import station as st
from nexuswave_test.station_mqtt import Account, account_from, broker_address, StationLink


def command(name: str, request_id: str = "r1", expires_ms: int = 10_000, node: str = st.TRANSMITTER) -> str:
    return json.dumps({"schema_version": "0.0.1", "msg_type": "node.command", "msg_id": request_id,
                       "timestamp_ms": 0, "source": "nexuswave-server", "destination": node, "expires_ms": expires_ms,
                       "payload": {"request_id": request_id, "name": name, "expires_ms": expires_ms}})


def answer(messages: list[st.Message]) -> tuple[str, str]:
    (message,) = messages
    body = json.loads(message.payload)
    return body["result"], body["payload"].get("reason", "")


def trace(plan: st.Scenario) -> list[tuple[str, str, str, bool]]:
    node = st.Station(plan)
    return [(m.node, m.topic, m.payload, m.retain) for t in range(plan.duration_s) for m in node.step(t, 1000 * t)]


class ScenarioTest(unittest.TestCase):
    def test_the_seed_fixes_the_scenario_and_every_message(self) -> None:
        for name in st.SCENARIO_NAMES:
            self.assertEqual(trace(st.scenario(name, 3)), trace(st.scenario(name, 3)), name)
        self.assertNotEqual(trace(st.scenario("clean", 1)), trace(st.scenario("clean", 2)))

    def test_every_fault_starts_after_the_beginning_and_ends_before_the_end(self) -> None:
        for name in st.FAULT_NODES:
            for seed in range(50):
                plan = st.scenario(name, seed)
                (fault,) = plan.faults
                self.assertTrue(5 <= fault.start_s <= 10 and 20 <= fault.end_s - fault.start_s <= 30, name)
                self.assertEqual(plan.duration_s, fault.end_s + 20)
        self.assertEqual(st.scenario("clean").faults, ())

    def test_impossible_scenarios_and_faults_are_refused(self) -> None:
        self.assertRaises(ValueError, st.scenario, "nothing")
        self.assertRaises(ValueError, st.Fault, "nothing", 0, 1)
        self.assertRaises(ValueError, st.Fault, "silence", 5, 5)
        self.assertRaises(ValueError, st.Fault, "silence", -1, 5)

    def test_rf_stays_off_in_every_scenario(self) -> None:
        for name in st.SCENARIO_NAMES:
            node = st.Station(st.scenario(name), remote_control=True)
            for t in range(node.plan.duration_s):
                node.step(t, t)
                self.assertFalse(node.transmitter.rf_on, name)

    def test_node_loss_says_nothing_and_the_node_comes_back_fresh(self) -> None:
        plan = st.Scenario("n", 1, 20, (st.Fault("node-loss", 5, 10),))
        node = st.Station(plan)
        for t in range(12):
            sent = {m.node for m in node.step(t, t)}
            self.assertEqual(st.MONITOR in sent, not 5 <= t < 10, t)
        self.assertEqual(node.booted[st.MONITOR], 10)

    def test_a_dropped_link_loses_packets_and_silences_the_output(self) -> None:
        node = st.Station(st.Scenario("l", 1, 20, (st.Fault("link-drop", 2, 4),)))
        chains = {}
        for t in range(6):
            for message in node.step(t, t):
                if message.topic == f"nexuswave/{st.IP_MPX}/chain":
                    chains[t] = json.loads(message.payload)
            self.assertEqual(node.measurements(t)["level_dbfs"] == -80.0, 2 <= t < 4)
        self.assertEqual(sorted(chains), [0, 1, 4, 5])
        self.assertEqual((chains[1]["rtp"]["lost"], chains[4]["rtp"]["lost"]), (0, 100))

    def test_silence_and_deviation_reach_the_monitor(self) -> None:
        silent = st.Station(st.Scenario("s", 1, 9, (st.Fault("silence", 2, 4),)))
        self.assertEqual(silent.measurements(3)["level_dbfs"], -80.0)
        self.assertLess(silent.measurements(4)["level_dbfs"], -16.0)
        loud = st.Station(st.Scenario("d", 1, 9, (st.Fault("deviation", 2, 4),)))
        self.assertGreater(loud.measurements(2)["deviation_khz"], 75.0)
        self.assertLess(loud.measurements(1)["deviation_khz"], 75.0)

    def test_messages_keep_to_the_contract_topics_and_envelope(self) -> None:
        for message in st.Station(st.scenario("clean")).step(0, 123):
            body = json.loads(message.payload)
            if message.topic.endswith("/chain"):
                self.assertTrue(message.retain)
                self.assertEqual(body["node_id"], message.node)
                continue
            self.assertEqual(message.topic, f"nexuswave/{message.node}/" + body["msg_type"].replace(".", "/"))
            self.assertEqual((body["source"], body["schema_version"], body["timestamp_ms"]), (message.node, "0.0.1", 123))


class TransmitterTest(unittest.TestCase):
    def station(self, remote: bool = True, *faults: st.Fault) -> st.Station:
        return st.Station(st.Scenario("t", 1, 60, faults), remote_control=remote)

    def test_remote_control_is_off_by_default(self) -> None:
        node = st.Station(st.scenario("clean"))
        self.assertEqual(answer(node.order(st.TRANSMITTER, command("transmitter.start"), 0, 0)),
                         ("nack", "remote_control_off"))
        self.assertFalse(node.transmitter.rf_on)

    def test_start_is_acknowledged_then_done_and_stop_the_same(self) -> None:
        node = self.station()
        self.assertEqual(answer(node.order(st.TRANSMITTER, command("transmitter.start"), 0, 0)), ("ack", ""))
        results = [json.loads(m.payload) for t in range(1, 6) for m in node.step(t, t)
                   if m.topic.endswith("/node/command/result")]
        self.assertEqual([(r["correlation_id"], r["result"]) for r in results], [("r1", "done")])
        self.assertTrue(node.transmitter.rf_on)
        self.assertEqual(answer(node.order(st.TRANSMITTER, command("transmitter.stop", "r2"), 6, 0)), ("ack", ""))
        for t in range(7, 12):
            node.step(t, t)
        self.assertFalse(node.transmitter.rf_on)

    def test_a_repeated_order_is_answered_again_and_not_carried_out_again(self) -> None:
        node = self.station()
        first = node.order(st.TRANSMITTER, command("transmitter.start"), 0, 0)
        self.assertEqual(answer(node.order(st.TRANSMITTER, command("transmitter.start"), 9, 0)), answer(first))
        self.assertEqual(node.transmitter.since_s, 0)

    def test_refusals(self) -> None:
        node = self.station()
        cases = [("x1", "transmitter.start", 0, ("nack", "expired")), ("x2", "format", 10, ("nack", "unknown_order")),
                 ("x3", "identify", 10, ("done", "")), ("x4", "restart", 10, ("done", "")),
                 ("x5", "transmitter.stop", 10, ("done", "already_off")), ("x6", "transmitter.start", 10, ("ack", "")),
                 ("x7", "transmitter.start", 10, ("nack", "refused")),
                 ("x8", "restart", 10, ("nack", "transmitter_not_off")), ("x9", "transmitter.stop", 10, ("ack", "")),
                 ("x10", "transmitter.stop", 10, ("nack", "refused"))]
        for request_id, name, expires_ms, expected in cases:
            got = node.order(st.TRANSMITTER, command(name, request_id, expires_ms), 1, 5)
            self.assertEqual(answer(got), expected, request_id)

    def test_an_open_interlock_refuses_a_start_and_drops_a_running_transmitter(self) -> None:
        node = self.station(True, st.Fault("order-nack", 5, 8))
        node.order(st.TRANSMITTER, command("transmitter.start"), 0, 0)
        for t in range(1, 6):
            node.step(t, t)
        self.assertFalse(node.transmitter.rf_on)
        self.assertEqual(answer(node.order(st.TRANSMITTER, command("transmitter.start", "r2"), 6, 0)),
                         ("nack", "refused"))

    def test_an_interlock_that_opens_while_starting_fails_the_order(self) -> None:
        node = self.station(True, st.Fault("order-nack", 1, 8))
        node.order(st.TRANSMITTER, command("transmitter.start"), 0, 0)
        results = [json.loads(m.payload) for m in node.step(1, 1) if m.topic.endswith("/result")]
        self.assertEqual([(r["result"], r["payload"]["reason"]) for r in results], [("failed", "fault")])

    def test_no_answer_while_the_fault_holds_and_none_to_a_wrong_message(self) -> None:
        node = self.station(True, st.Fault("order-timeout", 0, 5))
        self.assertEqual(node.order(st.TRANSMITTER, command("identify"), 1, 0), [])
        for data in ("", "{", "[]", "{}", command("identify", node=st.RDS)):
            self.assertEqual(node.order(st.TRANSMITTER, data, 6, 0), [], data)
        self.assertEqual(node.order(st.RDS, command("identify", node=st.RDS), 6, 0), [])


class LinkAndCommandLineTest(unittest.TestCase):
    def test_only_a_broker_of_this_computer_is_accepted(self) -> None:
        self.assertEqual(broker_address("mqtt://127.0.0.1:1999"), ("127.0.0.1", 1999))
        self.assertEqual(broker_address("mqtt://localhost"), ("localhost", 1883))
        for url in ("mqtt://192.168.1.2", "mqtts://broker.example", "http://127.0.0.1", "mqtt://u:p@127.0.0.1", ""):
            self.assertRaises(ValueError, broker_address, url)
        self.assertRaises(ValueError, StationLink, st.Station(st.scenario("clean")), "mqtt://10.0.0.1")

    def test_the_account_of_the_broker_comes_from_the_environment(self) -> None:
        local = "mqtt://127.0.0.1"
        self.assertEqual(account_from(local, {}), Account())
        self.assertEqual(broker_address("mqtts://localhost"), ("localhost", 8883))
        user = {"NEXUSWAVE_MQTT_USERNAME": "station"}
        with tempfile.TemporaryDirectory() as folder:
            kept = Path(folder) / "password"
            kept.write_bytes(b"from a file\r\n")
            read = account_from(local, {**user, "NEXUSWAVE_MQTT_PASSWORD_FILE": str(kept)})
            self.assertEqual(read, Account("station", "from a file"))
            self.assertNotIn("from a file", repr(read))
            kept.write_bytes(b"hidden\nsecond\n")
            for env in (
                {"NEXUSWAVE_MQTT_PASSWORD": "hidden"},
                {**user, "NEXUSWAVE_MQTT_PASSWORD": "hidden", "NEXUSWAVE_MQTT_PASSWORD_FILE": str(kept)},
                {**user, "NEXUSWAVE_MQTT_PASSWORD_FILE": str(kept)},
                {**user, "NEXUSWAVE_MQTT_PASSWORD_FILE": str(Path(folder) / "hidden")},
                {**user, "NEXUSWAVE_MQTT_CA_FILE": str(kept)},
            ):
                with self.assertRaises(ValueError) as refusal:
                    account_from(local, env)
                self.assertNotIn("hidden", str(refusal.exception))

    def run_main(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = st.main(list(args))
        return code, out.getvalue()

    def test_without_a_broker_it_only_prints(self) -> None:
        code, text = self.run_main("--scenario", "silence", "--seconds", "2")
        lines = [json.loads(line) for line in text.splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2 * len(st.Station(st.scenario("clean")).step(0, 0)))

    def test_a_far_broker_is_refused(self) -> None:
        code, text = self.run_main("--mqtt", "mqtt://10.0.0.1", "--seconds", "1")
        self.assertEqual(code, 2)
        self.assertIn("refused", text)


if __name__ == "__main__":
    unittest.main()
