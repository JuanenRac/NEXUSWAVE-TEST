"""Black-box acceptance of the accounts, the second factor, the audit log, the backups and the updates of
NEXUSWAVE-SERVER, over HTTP only: who may call what, what is off by default, what survives a restart and what is never
written down.

NEXUSWAVE_SERVER_DIR names a built server (`npm ci && npm run build`); without it these tests are skipped with a message
that says so. CI sets it to the current main of the server.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SERVER_DIR = os.environ.get("NEXUSWAVE_SERVER_DIR", "")
SKIP = "NEXUSWAVE_SERVER_DIR is not set; the acceptance tests of the server are skipped"
# (method, path, body, the roles besides admin that may)
ADMIN_ROUTES: tuple[tuple[str, str, dict[str, Any] | None, tuple[str, ...]], ...] = (
    ("GET", "/api/v1/users", None, ()),
    ("POST", "/api/v1/users", {"name": "x", "password": "0123456789abcdef", "role": "admin"}, ()),
    ("PATCH", "/api/v1/users/x", {"role": "admin"}, ()),
    ("DELETE", "/api/v1/users/x", None, ()),
    ("GET", "/api/v1/audit", None, ("technician",)),
    ("POST", "/api/v1/backup", {"passphrase": "0123456789abcdef"}, ()),
    ("POST", "/api/v1/restore", {"passphrase": "0123456789abcdef", "backup": {}, "confirm": "restore"}, ()),
    ("GET", "/api/v1/update", None, ("technician",)),
    ("POST", "/api/v1/update/check", {"component": "server"}, ("technician",)),
    ("POST", "/api/v1/update/package", {}, ()),
    ("POST", "/api/v1/update/apply", {"plan": "x", "confirm": "server"}, ()),
    ("POST", "/api/v1/update/rollback", {"component": "server", "confirm": "server"}, ()),
)


@unittest.skipUnless(SERVER_DIR, SKIP)
class AcceptanceTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.admin = secrets.token_urlsafe(32)
        self.process: subprocess.Popen[bytes] | None = None
        self.addCleanup(self.stop)
        self.start()

    def start(self, **settings: str) -> None:
        server = Path(SERVER_DIR).resolve()
        if not (server / "dist" / "server.mjs").is_file():
            raise AssertionError("NEXUSWAVE_SERVER_DIR holds no built server (dist/server.mjs)")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = {key: value for key, value in os.environ.items() if not key.startswith("NEXUSWAVE_") and key != "STATE_DIRECTORY"}
        env.update(NEXUSWAVE_PORT=str(port), NEXUSWAVE_DATA_DIR=str(self.data), NEXUSWAVE_ADMIN_TOKEN=self.admin, **settings)
        self.process = subprocess.Popen([shutil.which("node") or "node", "dist/server.mjs"], cwd=server, env=env,
                                        stdout=subprocess.DEVNULL)
        self.url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 20
        while True:
            try:
                self.call("GET", "/healthz", token=None)
                return
            except (URLError, OSError):
                if time.monotonic() > deadline or self.process.poll() is not None:
                    raise AssertionError("the server did not start") from None
                time.sleep(0.1)

    def stop(self) -> None:
        if self.process is not None:
            self.process.terminate()
            self.process.wait(timeout=10)
            self.process = None

    def call(self, method: str, path: str, body: dict[str, Any] | None = None, token: str | None = "") -> tuple[int, Any]:
        """(status, JSON body). The token is the one of the administrator unless another, or None, is given."""
        headers = {"content-type": "application/json"}
        token = self.admin if token == "" else token
        if token is not None:
            headers["authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode()
        try:
            with urlopen(Request(self.url + path, data=data, headers=headers, method=method), timeout=20) as response:
                return response.status, json.load(response)
        except HTTPError as refusal:
            with refusal:
                return refusal.code, json.load(refusal)

    def user(self, role: str) -> tuple[str, str]:
        name, password = f"u-{role}", secrets.token_urlsafe(16)
        self.assertEqual(self.call("POST", "/api/v1/users", {"name": name, "password": password, "role": role})[0], 201)
        return name, password

    def login(self, name: str, password: str) -> tuple[int, Any]:
        return self.call("POST", "/api/v1/login", {"name": name, "password": password}, token=None)

    def test_each_role_reaches_only_its_routes(self) -> None:
        # One address asks every route without a token: the limit of failed attempts has a test of its own.
        self.stop()
        self.start(NEXUSWAVE_AUTH_MAX_FAILURES="0")
        self.user("admin")
        for method, path, body, _ in ADMIN_ROUTES:
            self.assertEqual(self.call(method, path, body, token=None)[0], 401, path)
        for role in ("technician", "operator", "observer"):
            token = self.login(*self.user(role))[1]["token"]
            for method, path, body, allowed in ADMIN_ROUTES:
                status = self.call(method, path, body, token=token)[0]
                if role in allowed:
                    self.assertNotIn(status, (401, 403) if path != "/api/v1/update/check" else (401,), f"{role} {path}")
                else:
                    self.assertEqual(status, 403, f"{role} {path}")

    def test_updates_are_off_until_switched_on(self) -> None:
        self.assertEqual(self.call("GET", "/api/v1/update"), (200, {"enabled": False}))
        self.assertEqual(self.call("POST", "/api/v1/update/check", {"component": "server"}), (403, {"error": "update_off"}))

    def test_guessing_a_password_is_held_back(self) -> None:
        name, password = self.user("admin")
        for _ in range(10):
            self.assertEqual(self.login(name, password + "x")[0], 401)
        self.assertEqual(self.login(name, password), (429, {"error": "too_many_attempts"}))

    def test_accounts_and_the_audit_log_survive_a_restart_and_no_password_is_kept(self) -> None:
        name, password = self.user("admin")
        session = self.login(name, password)[1]["token"]
        self.stop()
        self.start()
        self.assertEqual(self.call("GET", "/api/v1/me", token=session)[0], 401)
        self.assertEqual(self.login(name, password)[0], 200)
        answer = self.call("GET", "/api/v1/audit")[1]
        self.assertTrue(answer["persistent"])
        self.assertTrue(any(entry["action"].startswith("user add") for entry in answer["entries"]))
        for path in self.data.rglob("*"):
            if path.is_file():
                self.assertNotIn(password.encode(), path.read_bytes(), path.name)
        self.assertNotIn(password, json.dumps(answer))


if __name__ == "__main__":
    unittest.main()
