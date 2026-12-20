"""NEXUSWAVE-TEST - tests of the simulator.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.cli import main
from nexuswave_test.simulator import heartbeat, tone


class SimulatorTest(unittest.TestCase):
    def test_heartbeat_fields(self):
        message = heartbeat("sim-1", 2, 10)
        self.assertEqual(message["msg_id"], "sim-1-2")
        self.assertTrue(message["payload"]["simulated"])

    def test_tone(self):
        samples = tone(1000, 48000, 48)
        self.assertAlmostEqual(max(samples), 1.0, places=3)
        with self.assertRaises(ValueError):
            tone(30000, 48000, 1)

    def test_command_line(self):
        self.assertEqual(main(["--count", "0"]), 0)


if __name__ == "__main__":
    unittest.main()
