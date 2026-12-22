"""NEXUSWAVE-TEST - the chain rejects a negative number of packets.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.chain import Scenario, run_chain


class NegativePacketsTest(unittest.TestCase):
    def test_negative_packets_are_rejected_with_a_clear_error(self):
        for packets in (-1, -200):
            with self.assertRaisesRegex(ValueError, "packets must not be negative"):
                run_chain(Scenario("bad", packets=packets))

    def test_zero_packets_still_gives_a_finite_report(self):
        report = run_chain(Scenario("empty", packets=0))
        self.assertEqual(report["min_latency_ms"], 0.0)
        self.assertEqual(report["loss_ratio"], 0.0)
        self.assertGreaterEqual(report["loss_ratio"], 0.0)


if __name__ == "__main__":
    unittest.main()
