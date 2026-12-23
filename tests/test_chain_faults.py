"""NEXUSWAVE-TEST - faults and latencies that cannot happen are refused.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.chain import Faults, Latencies, Scenario, run_chain

NAN, INF = float("nan"), float("inf")


class ImpossibleScenarioTest(unittest.TestCase):
    def test_impossible_faults_and_latencies_are_refused(self):
        cases = [Faults(loss_probability=value) for value in (-0.1, 1.5, NAN)]
        cases += [Faults(jitter_ms=value) for value in (-1.0, INF, NAN)]
        cases += [Faults(clock_drift_ppm=NAN), Faults(input_amplitude=-1.0), Faults(limiter_threshold=NAN)]
        for faults in cases:
            with self.subTest(faults=faults), self.assertRaises(ValueError):
                run_chain(Scenario("x", faults=faults))
        for latencies in (Latencies(network_ms=-1.0), Latencies(rds_ms=NAN)):
            with self.subTest(latencies=latencies), self.assertRaises(ValueError):
                run_chain(Scenario("x", latencies=latencies))

    def test_the_edges_are_accepted(self):
        report = run_chain(Scenario("edges", packets=10, latencies=Latencies(0.0, 0.0, 0.0, 0.0),
                                    faults=Faults(loss_probability=1.0, clock_drift_ppm=-50.0, input_amplitude=0.0)))
        self.assertEqual((report["packets_lost"], report["max_latency_ms"]), (10, 0.0))


if __name__ == "__main__":
    unittest.main()
