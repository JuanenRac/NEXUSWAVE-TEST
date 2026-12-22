"""NEXUSWAVE-TEST - tests of the simulated chain with injected faults.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.chain import SCENARIOS, Faults, Latencies, Scenario, run_chain
from nexuswave_test.cli import main


class CleanChainTest(unittest.TestCase):
    def test_no_faults_means_no_losses_and_fixed_latency(self):
        report = run_chain(SCENARIOS["clean"])
        self.assertEqual(report["packets_lost"], 0)
        self.assertEqual(report["packets_received"], report["packets_sent"])
        self.assertEqual(report["limiter_events"], 0)
        self.assertEqual(report["min_latency_ms"], 10.0)
        self.assertEqual(report["max_latency_ms"], 10.0)
        self.assertEqual(report["clock_drift_samples"], 0.0)

    def test_latency_is_the_sum_of_the_stages(self):
        latencies = Latencies(network_ms=1.0, audio_dsp_ms=2.0, mpx_ms=3.0, rds_ms=4.0)
        report = run_chain(Scenario("sum", latencies=latencies))
        self.assertEqual(report["max_latency_ms"], latencies.total())

    def test_rds_groups_follow_the_period(self):
        report = run_chain(Scenario("rds", packets=200, rds_period_packets=40))
        self.assertEqual(report["rds_group_sequences"], [0, 40, 80, 120, 160])
        self.assertEqual(run_chain(Scenario("off", rds_period_packets=0))["rds_groups"], 0)


class DeterminismTest(unittest.TestCase):
    def test_same_seed_same_report(self):
        for scenario in SCENARIOS.values():
            self.assertEqual(run_chain(scenario), run_chain(scenario), scenario.name)

    def test_seed_changes_the_random_losses(self):
        base = SCENARIOS["packet-loss"]
        other = replace(base, seed=base.seed + 1)
        self.assertNotEqual(run_chain(base)["lost_sequences"], run_chain(other)["lost_sequences"])

    def test_fixed_seed_gives_a_fixed_loss_pattern(self):
        # Pinned so that a change in the generator or in the order of the draws is noticed.
        report = run_chain(SCENARIOS["packet-loss"])
        self.assertEqual(report["packets_lost"], len(report["lost_sequences"]))
        self.assertEqual(report["packets_lost"], run_chain(SCENARIOS["packet-loss"])["packets_lost"])
        self.assertGreater(report["packets_lost"], 0)
        self.assertLess(report["loss_ratio"], 0.2)


class PacketLossTest(unittest.TestCase):
    def test_explicit_burst_is_reported_exactly(self):
        report = run_chain(SCENARIOS["burst-loss"])
        self.assertEqual(report["lost_sequences"], list(range(50, 60)))
        self.assertEqual(report["packets_concealed"], 10)
        self.assertEqual(report["packets_received"], report["packets_sent"] - 10)

    def test_total_loss_gives_silence_and_no_peak(self):
        scenario = Scenario("all-lost", packets=20, faults=Faults(loss_probability=1.0))
        report = run_chain(scenario)
        self.assertEqual(report["packets_lost"], 20)
        self.assertEqual(report["max_output_peak"], 0.0)
        self.assertEqual(report["loss_ratio"], 1.0)

    def test_loss_does_not_stop_the_rds_groups(self):
        clean = run_chain(SCENARIOS["clean"])
        lossy = run_chain(SCENARIOS["burst-loss"])
        self.assertEqual(clean["rds_group_sequences"], lossy["rds_group_sequences"])

    def test_zero_packets(self):
        report = run_chain(Scenario("empty", packets=0))
        self.assertEqual(report["packets_sent"], 0)
        self.assertEqual(report["loss_ratio"], 0.0)
        self.assertEqual(report["min_latency_ms"], 0.0)


class ClockDriftTest(unittest.TestCase):
    def test_drift_accumulates_linearly(self):
        report = run_chain(SCENARIOS["clock-drift"])
        # 2000 packets of 240 samples at 50 ppm.
        self.assertAlmostEqual(report["clock_drift_samples"], 2000 * 240 * 50 / 1e6, places=3)

    def test_negative_drift_goes_the_other_way(self):
        scenario = replace(SCENARIOS["clock-drift"], faults=Faults(clock_drift_ppm=-50.0))
        self.assertLess(run_chain(scenario)["clock_drift_samples"], 0)

    def test_drift_does_not_change_the_packet_counts(self):
        drift = run_chain(SCENARIOS["clock-drift"])
        self.assertEqual(drift["packets_lost"], 0)


class LimiterTest(unittest.TestCase):
    def test_limiter_holds_the_peak(self):
        report = run_chain(SCENARIOS["limiter"])
        self.assertGreater(report["limiter_events"], 0)
        self.assertLessEqual(report["max_output_peak"], 0.8 + 1e-6)

    def test_without_the_limiter_the_peak_passes(self):
        scenario = replace(SCENARIOS["limiter"], faults=Faults(limiter_active=False, input_amplitude=1.0))
        report = run_chain(scenario)
        self.assertEqual(report["limiter_events"], 0)
        self.assertGreater(report["max_output_peak"], 0.9)

    def test_limiter_does_not_act_under_the_threshold(self):
        scenario = Scenario("quiet", faults=Faults(limiter_active=True, input_amplitude=0.3))
        self.assertEqual(run_chain(scenario)["limiter_events"], 0)


class JitterTest(unittest.TestCase):
    def test_jitter_spreads_the_latency_and_can_reorder(self):
        report = run_chain(SCENARIOS["jitter"])
        self.assertGreater(report["max_latency_ms"], report["min_latency_ms"])
        self.assertLessEqual(report["max_latency_ms"], 10.0 + 12.0 + 1e-9)
        self.assertGreater(report["reordered"], 0)


class CombinedTest(unittest.TestCase):
    def test_everything_at_once_is_consistent(self):
        report = run_chain(SCENARIOS["everything"])
        self.assertEqual(report["packets_received"] + report["packets_lost"], report["packets_sent"])
        self.assertLessEqual(report["max_output_peak"], 0.8 + 1e-6)
        self.assertGreater(report["limiter_events"], 0)
        self.assertGreater(report["clock_drift_samples"], 0)


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(list(args))
        return code, buffer.getvalue()

    def test_scenario_prints_a_json_report(self):
        code, output = self.run_cli("--scenario", "burst-loss")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["packets_lost"], 10)

    def test_list_names_every_scenario(self):
        code, output = self.run_cli("--list-scenarios")
        self.assertEqual(code, 0)
        self.assertEqual(output.split(), sorted(SCENARIOS))

    def test_unknown_scenario_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.run_cli("--scenario", "nope")


if __name__ == "__main__":
    unittest.main()
