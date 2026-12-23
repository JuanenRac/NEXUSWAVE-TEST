"""NEXUSWAVE-TEST - simulated nodes reach a real NEXUSWAVE-SERVER and appear in its node list.

Skipped unless NEXUSWAVE_SERVER_DIR names a built server, as in the other acceptance tests.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.drive import drive

SERVER_DIR = os.environ.get("NEXUSWAVE_SERVER_DIR", "")


@unittest.skipUnless(SERVER_DIR, "NEXUSWAVE_SERVER_DIR is not set; the tests against a server are skipped")
class SimulatedNodesTest(unittest.TestCase):
    def setUp(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.url, self.token = f"http://127.0.0.1:{port}", secrets.token_urlsafe(32)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("NEXUSWAVE_") and key != "STATE_DIRECTORY"}
        env.update(NEXUSWAVE_PORT=str(port), NEXUSWAVE_INGEST_TOKEN=self.token)
        process = subprocess.Popen([shutil.which("node") or "node", "dist/server.mjs"], cwd=Path(SERVER_DIR).resolve(),
                                   env=env, stdout=subprocess.DEVNULL)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)
        deadline = time.monotonic() + 20
        while True:
            try:
                with urlopen(self.url + "/healthz", timeout=5):
                    return
            except OSError:
                if time.monotonic() > deadline or process.poll() is not None:
                    self.fail("the server did not start")
                time.sleep(0.1)

    def test_driven_nodes_are_listed_as_online(self) -> None:
        self.assertEqual(drive(self.url, self.token, ["sim-1", "sim-2"], 1), (2, None))
        with urlopen(self.url + "/api/v1/nodes", timeout=5) as answer:
            nodes = json.load(answer)["nodes"]
        self.assertEqual({node["node_id"]: node["online"] for node in nodes}, {"sim-1": True, "sim-2": True})

    def test_a_wrong_token_is_refused(self) -> None:
        self.assertEqual(drive(self.url, secrets.token_urlsafe(32), ["sim-1"], 3), (0, 401))


if __name__ == "__main__":
    unittest.main()
