"""NEXUSWAVE-TEST - the sender of simulated heartbeats, against a stand-in server on the loopback.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import io
import json
import os
import socket
import sys
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_test.drive import check_address, drive, main

TOKEN = "test-token-not-a-secret-0123456789"


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["content-length"]))
        self.server.seen.append((self.path, self.headers["authorization"], json.loads(body)))
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("location", "/elsewhere")
        self.send_header("content-length", "0")
        self.end_headers()

    def log_message(self, *_args):
        pass


class DriveTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.seen, self.server.status = [], 202
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def run_main(self, *args, token=TOKEN):
        output = io.StringIO()
        with mock.patch.dict(os.environ, {"NEXUSWAVE_INGEST_TOKEN": token}), redirect_stdout(output):
            code = main([*args, "--server", self.url, "--interval", "0"])
        return code, output.getvalue()

    def test_every_node_sends_each_round(self):
        waits = []
        self.assertEqual(drive(self.url, TOKEN, ["a", "b"], 3, 1.5, waits.append), (6, None))
        self.assertEqual(waits, [1.5, 1.5])
        self.assertEqual({path for path, _, _ in self.server.seen}, {"/api/v1/messages"})
        self.assertEqual({auth for _, auth, _ in self.server.seen}, {f"Bearer {TOKEN}"})
        messages = [message for _, _, message in self.server.seen]
        self.assertEqual([message["source"] for message in messages], ["a", "b"] * 3)
        self.assertEqual(len({message["msg_id"] for message in messages}), 6)
        self.assertTrue(all(message["payload"]["simulated"] for message in messages))

    def test_it_stops_at_the_first_refusal_and_follows_no_redirect(self):
        for status in (401, 429, 302):
            self.server.seen, self.server.status = [], status
            with self.subTest(status):
                code, output = self.run_main("a", "b", "--count", "5")
                self.assertEqual((code, len(self.server.seen)), (1, 1))
                self.assertIn(str(status), output)
                self.assertNotIn(TOKEN, output)

    def test_wrong_input_sends_nothing(self):
        for args, token in ((("Bad Node",), TOKEN), (("a", "--count", "0"), TOKEN), (("a",), ""), (("a",), "with blank")):
            with self.subTest(args=args, token=token):
                self.assertEqual(self.run_main(*args, token=token)[0], 2)
        self.assertEqual(self.server.seen, [])

    def test_the_token_stays_on_this_computer_or_travels_encrypted(self):
        for url in ("http://localhost:1", "http://127.0.0.1:1/", "http://[::1]:1", "https://server.example"):
            self.assertEqual(check_address(url), url.rstrip("/"))
        for url in ("http://192.168.1.10", "http://server.example", "ftp://127.0.0.1", "https://u:p@host", "127.0.0.1"):
            with self.subTest(url), self.assertRaises(ValueError):
                check_address(url)

    def test_a_server_that_is_not_there_is_reported(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.url = f"http://127.0.0.1:{probe.getsockname()[1]}"
            code, output = self.run_main("a")
        self.assertEqual(code, 2)
        self.assertIn("cannot be reached", output)


if __name__ == "__main__":
    unittest.main()
