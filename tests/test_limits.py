"""NEXUSWAVE-TEST - limits and contract of the simulator and of the simulated chain.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import io
import json
import math
import os
import re
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.chain import (PACKET_MS, SAMPLE_RATE_HZ, SAMPLES_PER_PACKET, SCENARIOS, Faults, Latencies,
                                  Scenario, run_chain)
from nexuswave_test.cli import main
from nexuswave_test.simulator import heartbeat, tone

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
HEARTBEAT_KEYS = {"schema_version", "msg_type", "msg_id", "timestamp_ms", "source", "payload"}


class HeartbeatContractTest(unittest.TestCase):
    def test_fields_match_the_envelope_contract(self):
        message = heartbeat("sim-1", 3, 42)
        self.assertEqual(set(message), HEARTBEAT_KEYS)
        self.assertEqual(message["schema_version"], "0.0.1")
        self.assertEqual(message["msg_type"], "state.heartbeat")
        self.assertEqual(message["timestamp_ms"], 42)
        self.assertIsNotNone(IDENTIFIER.fullmatch(message["source"]))
        self.assertIsInstance(message["payload"], dict)

    def test_zero_timestamp_is_kept_not_replaced_by_the_clock(self):
        self.assertEqual(heartbeat("sim-1", 0, 0)["timestamp_ms"], 0)

    def test_default_timestamp_is_a_non_negative_integer(self):
        stamp = heartbeat("sim-1", 0)["timestamp_ms"]
        self.assertIsInstance(stamp, int)
        self.assertGreater(stamp, 0)

    def test_sequences_give_distinct_ids(self):
        ids = {heartbeat("sim-1", n, 0)["msg_id"] for n in range(100)}
        self.assertEqual(len(ids), 100)

    def test_message_survives_a_json_round_trip(self):
        message = heartbeat("sim-1", 1, 5)
        self.assertEqual(json.loads(json.dumps(message)), message)

    def test_core_contract_accepts_it_when_available(self):
        named = os.environ.get("NEXUSWAVE_CORE_DIR", "")
        core = (Path(named) if named else ROOT.parent / "NEXUSWAVE-CORE") / "src"
        if not core.is_dir():
            # CI names the checkout: there a missing one is a failure, not a skip.
            self.assertFalse(named, f"NEXUSWAVE_CORE_DIR has no src folder: {named}")
            self.skipTest("NEXUSWAVE-CORE is not next to this repository")
        sys.path.insert(0, str(core))
        try:
            from nexuswave_core.contracts import validate
        finally:
            sys.path.remove(str(core))
        self.assertEqual(validate("envelope", heartbeat("sim-1", 1, 5)), [])


class ToneLimitsTest(unittest.TestCase):
    def test_nyquist_is_accepted_and_just_above_is_refused(self):
        self.assertEqual(len(tone(24000, 48000, 4)), 4)
        with self.assertRaises(ValueError):
            tone(24000.001, 48000, 4)

    def test_negative_frequency_and_bad_rate_are_refused(self):
        for args in ((-1, 48000), (100, 0), (100, -48000)):
            with self.assertRaises(ValueError, msg=repr(args)):
                tone(args[0], args[1], 4)

    def test_zero_frequency_is_silence_and_zero_count_is_empty(self):
        self.assertEqual(tone(0, 48000, 5), [0.0] * 5)
        self.assertEqual(tone(1000, 48000, 0), [])

    def test_amplitude_scales_and_zero_is_silent(self):
        full = tone(1000, 48000, 48)
        half = tone(1000, 48000, 48, 0.5)
        for a, b in zip(full, half):
            self.assertAlmostEqual(a * 0.5, b, places=12)
        self.assertEqual(max(abs(s) for s in tone(1000, 48000, 48, 0.0)), 0.0)

    def test_samples_are_finite_and_within_the_amplitude(self):
        for sample in tone(997.0, 48000, 4800, 0.7):
            self.assertTrue(math.isfinite(sample))
            self.assertLessEqual(abs(sample), 0.7 + 1e-12)

    def test_whole_periods_return_to_the_start(self):
        samples = tone(1000, 48000, 49)
        self.assertAlmostEqual(samples[0], samples[48], places=9)


class ChainConstantsTest(unittest.TestCase):
    def test_packet_size_follows_the_sample_rate(self):
        self.assertEqual(SAMPLES_PER_PACKET * 1000, SAMPLE_RATE_HZ * PACKET_MS)
        self.assertEqual(SAMPLES_PER_PACKET, 240)


class ReportInvariantsTest(unittest.TestCase):
    def test_every_scenario_report_is_finite_and_consistent(self):
        for scenario in SCENARIOS.values():
            report = run_chain(scenario)
            with self.subTest(scenario.name):
                for key, value in report.items():
                    if isinstance(value, float):
                        self.assertTrue(math.isfinite(value), key)
                self.assertEqual(report["packets_received"] + report["packets_lost"], report["packets_sent"])
                self.assertEqual(report["packets_lost"], len(report["lost_sequences"]))
                self.assertEqual(report["lost_sequences"], sorted(set(report["lost_sequences"])))
                self.assertTrue(all(0 <= n < scenario.packets for n in report["lost_sequences"]))
                self.assertTrue(0.0 <= report["loss_ratio"] <= 1.0)
                self.assertLessEqual(report["min_latency_ms"], report["max_latency_ms"])
                self.assertEqual(report["rds_groups"], len(report["rds_group_sequences"]))

    def test_report_is_plain_json(self):
        for scenario in SCENARIOS.values():
            report = run_chain(scenario)
            self.assertEqual(json.loads(json.dumps(report)), report, scenario.name)

    def test_scenario_names_match_their_keys_and_seeds_are_fixed(self):
        for key, scenario in SCENARIOS.items():
            self.assertEqual(key, scenario.name)
            self.assertEqual(scenario.seed, 7)

    def test_running_does_not_change_the_scenario(self):
        scenario = SCENARIOS["everything"]
        before = (scenario, scenario.faults, scenario.latencies)
        run_chain(scenario)
        self.assertEqual(before, (scenario, scenario.faults, scenario.latencies))


class FaultLimitsTest(unittest.TestCase):
    def test_zero_loss_probability_never_loses(self):
        self.assertEqual(run_chain(Scenario("a", packets=500, faults=Faults(loss_probability=0.0)))["packets_lost"], 0)

    def test_random_and_explicit_losses_are_counted_once(self):
        faults = Faults(loss_probability=1.0, lost_sequences=frozenset({0, 1, 2}))
        report = run_chain(Scenario("both", packets=10, faults=faults))
        self.assertEqual(report["packets_lost"], 10)
        self.assertEqual(report["packets_concealed"], 10)

    def test_explicit_losses_outside_the_run_are_ignored(self):
        faults = Faults(lost_sequences=frozenset({-1, 10, 999}))
        self.assertEqual(run_chain(Scenario("out", packets=10, faults=faults))["packets_lost"], 0)

    def test_first_and_last_packet_can_be_lost(self):
        faults = Faults(lost_sequences=frozenset({0, 9}))
        report = run_chain(Scenario("ends", packets=10, faults=faults))
        self.assertEqual(report["lost_sequences"], [0, 9])

    def test_faults_do_not_shift_each_others_random_draws(self):
        base = Scenario("a", seed=3, packets=300, faults=Faults(loss_probability=0.1))
        more = replace(base, faults=Faults(loss_probability=0.1, jitter_ms=9.0, limiter_active=True,
                                           clock_drift_ppm=20.0))
        self.assertEqual(run_chain(base)["lost_sequences"], run_chain(more)["lost_sequences"])

    def test_higher_loss_probability_loses_a_superset(self):
        low = run_chain(Scenario("l", seed=5, packets=400, faults=Faults(loss_probability=0.05)))
        high = run_chain(Scenario("h", seed=5, packets=400, faults=Faults(loss_probability=0.30)))
        self.assertTrue(set(low["lost_sequences"]) <= set(high["lost_sequences"]))

    def test_no_jitter_means_no_reordering_and_fixed_latency(self):
        report = run_chain(Scenario("steady", packets=100))
        self.assertEqual(report["reordered"], 0)
        self.assertEqual(report["min_latency_ms"], report["max_latency_ms"])

    def test_jitter_never_goes_below_the_fixed_latency_or_above_the_peak(self):
        for jitter in (0.5, 5.0, 40.0):
            report = run_chain(Scenario("j", packets=300, faults=Faults(jitter_ms=jitter)))
            self.assertGreaterEqual(report["min_latency_ms"], Latencies().total())
            self.assertLessEqual(report["max_latency_ms"], Latencies().total() + jitter + 1e-9)

    def test_lost_packets_still_count_the_fixed_latency(self):
        report = run_chain(Scenario("lost", packets=5, faults=Faults(loss_probability=1.0)))
        self.assertEqual(report["min_latency_ms"], Latencies().total())

    def test_drift_is_linear_in_packets_and_in_ppm(self):
        def drift(packets, ppm):
            return run_chain(Scenario("d", packets=packets, faults=Faults(clock_drift_ppm=ppm)))["clock_drift_samples"]

        self.assertAlmostEqual(drift(2000, 10.0) * 2, drift(2000, 20.0), places=3)
        self.assertAlmostEqual(drift(1000, 100.0) * 2, drift(2000, 100.0), places=3)
        self.assertEqual(drift(2000, 0.0), 0.0)

    def test_silent_input_is_never_limited(self):
        faults = Faults(limiter_active=True, input_amplitude=0.0)
        report = run_chain(Scenario("silent", faults=faults))
        self.assertEqual((report["limiter_events"], report["max_output_peak"]), (0, 0.0))

    def test_peak_is_the_amplitude_without_limiter(self):
        report = run_chain(Scenario("level", faults=Faults(input_amplitude=0.5)))
        self.assertAlmostEqual(report["max_output_peak"], 0.5, places=3)

    def test_limiter_threshold_is_what_holds_the_peak(self):
        for threshold in (0.2, 0.5, 0.9):
            faults = Faults(limiter_active=True, limiter_threshold=threshold, input_amplitude=1.0)
            report = run_chain(Scenario("t", faults=faults))
            self.assertAlmostEqual(report["max_output_peak"], threshold, places=5)

    def test_limiter_threshold_above_the_signal_does_not_act(self):
        faults = Faults(limiter_active=True, limiter_threshold=1.0, input_amplitude=1.0)
        self.assertEqual(run_chain(Scenario("t", faults=faults))["limiter_events"], 0)

    def test_limiter_acts_on_every_packet_that_has_a_peak(self):
        faults = Faults(limiter_active=True, limiter_threshold=0.5, input_amplitude=1.0)
        report = run_chain(Scenario("all", packets=50, faults=faults))
        self.assertEqual(report["limiter_events"], 50)

    def test_lost_packets_are_not_limited(self):
        faults = Faults(limiter_active=True, limiter_threshold=0.5, input_amplitude=1.0,
                        lost_sequences=frozenset(range(10)))
        report = run_chain(Scenario("gap", packets=50, faults=faults))
        self.assertEqual(report["limiter_events"], 40)

    def test_tone_above_nyquist_is_refused_by_the_chain(self):
        with self.assertRaises(ValueError):
            run_chain(Scenario("bad", tone_hz=30000.0))

    def test_rds_period_longer_than_the_run_gives_a_single_group(self):
        report = run_chain(Scenario("rds", packets=10, rds_period_packets=1000))
        self.assertEqual(report["rds_group_sequences"], [0])

    def test_one_packet(self):
        report = run_chain(Scenario("one", packets=1))
        self.assertEqual((report["packets_sent"], report["packets_received"], report["rds_groups"]), (1, 1, 1))


class CommandLineLimitsTest(unittest.TestCase):
    def run_cli(self, *args):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(list(args))
        return code, buffer.getvalue()

    def test_count_prints_that_many_heartbeats(self):
        code, output = self.run_cli("--count", "3", "--node-id", "mpx-1")
        self.assertEqual(code, 0)
        lines = output.splitlines()
        self.assertEqual(len(lines), 3)
        for index, line in enumerate(lines):
            message = json.loads(line)
            self.assertEqual(message["source"], "mpx-1")
            self.assertEqual(message["payload"]["sequence"], index)

    def test_zero_and_negative_counts_print_nothing(self):
        for count in ("0", "-2"):
            self.assertEqual(self.run_cli("--count", count), (0, ""))

    def test_count_must_be_an_integer(self):
        with self.assertRaises(SystemExit):
            self.run_cli("--count", "x")

    def test_list_wins_over_scenario(self):
        code, output = self.run_cli("--list-scenarios", "--scenario", "clean")
        self.assertEqual((code, output.split()), (0, sorted(SCENARIOS)))

    def test_every_scenario_runs_from_the_command_line(self):
        for name in SCENARIOS:
            code, output = self.run_cli("--scenario", name)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output), run_chain(SCENARIOS[name]), name)


if __name__ == "__main__":
    unittest.main()
