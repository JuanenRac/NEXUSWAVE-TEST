"""NEXUSWAVE-TEST - tests of the python -m entry point and of the default output of the command line.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

import contextlib
import io
import json
import runpy
import sys
import unittest
from unittest import mock

from nexuswave_test.cli import main


def capture(call):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = call()
    return result, out.getvalue()


class EntryPointTest(unittest.TestCase):
    def test_python_dash_m_prints_and_exits_with_the_status(self):
        with mock.patch.object(sys, "argv", ["nexuswave_test", "--list-scenarios"]):
            def run():
                with self.assertRaises(SystemExit) as stop:
                    runpy.run_module("nexuswave_test", run_name="__main__")
                return stop.exception.code

            code, output = capture(run)
        self.assertEqual(code, 0)
        self.assertIn("burst-loss", output.split())

    def test_without_options_one_heartbeat_of_the_default_node_is_printed(self):
        code, output = capture(lambda: main([]))
        self.assertEqual(code, 0)
        lines = output.splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("sim-1", json.dumps(json.loads(lines[0])))

    def test_count_and_node_id_are_honoured_and_zero_prints_nothing(self):
        _, output = capture(lambda: main(["--node-id", "n-7", "--count", "3"]))
        lines = output.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(all("n-7" in line for line in lines))
        self.assertEqual(capture(lambda: main(["--count", "0"]))[1], "")


if __name__ == "__main__":
    unittest.main()
