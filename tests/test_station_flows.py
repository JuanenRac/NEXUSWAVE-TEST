"""NEXUSWAVE-TEST - end to end through the Python client of the SDK: a built NEXUSWAVE-SERVER with sign-in required, its
simulated main and backup chain and simulated updates, and its HTTPS front serving a built NEXUSWAVE-Studio.

Needs NEXUSWAVE_SERVER_DIR (built with `npm ci && npm run build`) and NEXUSWAVE_SDK_DIR (a checkout); the test of the
front also needs NEXUSWAVE_STUDIO_DIR (built) and the program `openssl`. Without them the tests are skipped, unless
NEXUSWAVE_REQUIRE_E2E=1 (CI), which makes what is missing an error. No RF exists here: everything is simulated.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Callable, Iterator
from unittest import mock
from urllib.request import urlopen

SERVER_DIR = os.environ.get("NEXUSWAVE_SERVER_DIR", "")
SDK_DIR = os.environ.get("NEXUSWAVE_SDK_DIR", "")
STUDIO_DIR = os.environ.get("NEXUSWAVE_STUDIO_DIR", "")
REQUIRED = os.environ.get("NEXUSWAVE_REQUIRE_E2E") == "1"
MISSING = [name for name, there in (("NEXUSWAVE_SERVER_DIR", SERVER_DIR), ("NEXUSWAVE_SDK_DIR", SDK_DIR)) if not there]
FRONT_MISSING = MISSING + [name for name, there in (
    ("NEXUSWAVE_STUDIO_DIR", STUDIO_DIR), ("openssl", shutil.which("openssl"))) if not there]

if SDK_DIR:
    sys.path.insert(0, str(Path(SDK_DIR).resolve() / "python"))
    from nexuswave_sdk import NexuswaveClient, NexuswaveError, make_envelope

# The simulated chain of the server; its main leg loses the link 60 s after the start, so a test has to be over by then.
CHAIN = "program-sim"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def one_time_code(secret: str) -> str:
    """RFC 6238 with SHA-1, 6 digits, 30 s."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
    start = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[start:start + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


class Installation(unittest.TestCase):
    """A server of its own for each test, with a data folder, and clients signed in as each role."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ingest, self.admin_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.start("dist/server.mjs", {
            "NEXUSWAVE_PORT": str(self.port), "NEXUSWAVE_DATA_DIR": str(self.folder / "data"),
            "NEXUSWAVE_INGEST_TOKEN": self.ingest, "NEXUSWAVE_ADMIN_TOKEN": self.admin_token,
            "NEXUSWAVE_REQUIRE_LOGIN": "1", "NEXUSWAVE_SIMULATE_CHAIN": "1", "NEXUSWAVE_UPDATE_SIMULATE": "1",
            "NEXUSWAVE_TRUSTED_PROXY": "127.0.0.2"}, self.port)
        self.passwords: dict[str, str] = {}

    def start(self, program: str, settings: dict[str, str], port: int) -> None:
        server = Path(SERVER_DIR).resolve()
        if not (server / program).is_file():
            raise AssertionError(f"NEXUSWAVE_SERVER_DIR holds no built {program}")
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("NEXUSWAVE_") and key != "STATE_DIRECTORY"}
        env.update(settings)
        process = subprocess.Popen([shutil.which("node") or "node", program], cwd=server, env=env,
                                   stdout=subprocess.DEVNULL)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)
        deadline = time.monotonic() + 30
        while True:
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    return
            if time.monotonic() > deadline or process.poll() is not None:
                self.fail(f"{program} did not start")
            time.sleep(0.05)

    def client(self, url: str | None = None) -> "NexuswaveClient":
        return NexuswaveClient(url or self.url, self.ingest, timeout=10)

    def make_accounts(self) -> None:
        first = NexuswaveClient(self.url, admin_token=self.admin_token, timeout=10)
        for role in ("admin", "technician", "operator", "observer"):
            self.passwords[role] = secrets.token_urlsafe(16)
            first.create_user(f"u-{role}", self.passwords[role], role)

    def signed_in(self, role: str, url: str | None = None) -> "NexuswaveClient":
        client = self.client(url)
        self.assertEqual(client.login(f"u-{role}", self.passwords[role])["role"], role)
        return client

    def refused(self, status: int, code: str, call: Callable[..., Any], *args: Any, **options: Any) -> None:
        with self.assertRaises(NexuswaveError) as caught:
            call(*args, **options)
        self.assertEqual((caught.exception.status, caught.exception.code), (status, code))


@unittest.skipIf(MISSING and not REQUIRED, "skipped, missing: " + ", ".join(MISSING))
class SignInAndRolesTest(Installation):
    def setUp(self) -> None:
        self.assertEqual(MISSING, [], "the end-to-end tests are required here")
        super().setUp()
        self.make_accounts()

    def test_nothing_is_read_without_signing_in_and_a_sign_out_ends_the_session(self) -> None:
        nobody = self.client()
        self.refused(401, "unauthorized", nobody.nodes)
        observer = self.signed_in("observer")
        self.assertEqual(observer.me()["name"], "u-observer")
        self.assertEqual(observer.nodes(), [])
        observer.logout()
        self.refused(401, "unauthorized", observer.nodes)

    def test_each_role_does_what_it_may_and_no_more(self) -> None:
        for role in ("observer", "operator", "technician", "admin"):
            client = self.signed_in(role)
            if role == "observer":
                self.refused(403, "forbidden", client.commands)
                self.refused(403, "forbidden", client.select_redundancy_leg, CHAIN, "backup")
            else:
                self.assertEqual(client.commands(), [], role)
            if role in ("observer", "operator"):
                self.refused(403, "forbidden", client.server_info)
                self.refused(403, "forbidden", client.update_status)
            else:
                self.assertIn("health", client.server_info(), role)
            if role == "admin":
                self.assertEqual(len(client.users()), 4)
            else:
                self.refused(403, "forbidden", client.users)

    def test_the_second_factor_and_a_recovery_code_used_once(self) -> None:
        name, password = "u-operator", self.passwords["operator"]
        operator = self.signed_in("operator")
        secret = operator.setup_two_factor(password)["secret"]
        codes = operator.confirm_two_factor(one_time_code(secret))["recovery_codes"]
        other = self.client()
        self.refused(401, "code_required", other.login, name, password)
        session = other.login(name, password, codes[0])
        self.assertEqual((session["totp"], session["recovery_codes_left"]), (True, len(codes) - 1))
        self.refused(401, "unauthorized", self.client().login, name, password, codes[0])


@unittest.skipIf(MISSING and not REQUIRED, "skipped, missing: " + ", ".join(MISSING))
class AlarmsAndEventsTest(Installation):
    def setUp(self) -> None:
        self.assertEqual(MISSING, [], "the end-to-end tests are required here")
        super().setUp()
        self.make_accounts()

    def alarm(self, active: bool) -> None:
        self.client().send(make_envelope("node.alarm.event", "sim-monitor", {
            "code": "level_silence", "severity": "critical", "active": active}))

    def test_an_alarm_is_raised_acknowledged_by_a_person_and_cleared(self) -> None:
        operator, observer = self.signed_in("operator"), self.signed_in("observer")
        self.alarm(True)
        (active,) = observer.alarms()["active"]
        self.assertEqual((active["node_id"], active["code"], active["acknowledged"]),
                         ("sim-monitor", "level_silence", False))
        self.refused(403, "forbidden", observer.acknowledge_alarm, "sim-monitor", "level_silence")
        state = operator.acknowledge_alarm("sim-monitor", "level_silence")
        self.assertEqual((state["acknowledged"], state["acknowledged_by"]), (True, "u-operator"))
        self.alarm(False)
        after = observer.alarms()
        self.assertEqual(after["active"], [])
        self.assertEqual([entry["kind"] for entry in after["history"]][0], "cleared")
        self.refused(404, "not_found", operator.acknowledge_alarm, "sim-monitor", "level_silence")
        actions = [entry["action"] for entry in self.signed_in("admin").audit()["entries"]]
        self.assertIn("acknowledge alarm", actions)

    def events_of(self, client: "NexuswaveClient") -> Iterator[list[dict[str, Any]]]:
        events = client.events(idle_timeout=10)
        self.addCleanup(events.close)  # type: ignore[attr-defined]
        return events

    def test_the_event_channel_sends_the_nodes_and_closes_when_the_session_ends(self) -> None:
        with self.assertRaises(ConnectionError):
            next(self.client().events(idle_timeout=10))
        observer = self.signed_in("observer")
        events = self.events_of(observer)
        self.assertEqual(next(events), [])
        self.client().send(make_envelope("state.heartbeat", "sim-audio", {}))
        self.assertEqual([(node["node_id"], node["online"]) for node in next(events)], [("sim-audio", True)])
        observer.logout()
        self.client().send(make_envelope("state.heartbeat", "sim-rds", {}))
        self.assertEqual(list(events), [], "a signed out listener gets nothing more")


@unittest.skipIf(MISSING and not REQUIRED, "skipped, missing: " + ", ".join(MISSING))
class RedundancyTest(Installation):
    def setUp(self) -> None:
        self.assertEqual(MISSING, [], "the end-to-end tests are required here")
        super().setUp()
        self.make_accounts()

    def test_an_operator_selects_the_backup_leg_and_releases_it(self) -> None:
        operator = self.signed_in("operator")
        state = operator.redundancy()
        self.assertTrue(state["simulated"])
        (chain,) = state["chains"]
        self.assertEqual((chain["chain_id"], chain["active"], chain["mode"], chain["locks"]),
                         (CHAIN, "main", "automatic", []))
        last = max(event["sequence"] for event in operator.redundancy_events(CHAIN))

        selected = operator.select_redundancy_leg(CHAIN, "backup")
        self.assertEqual((selected["active"], selected["mode"], selected["term"]), ("backup", "manual", 1))
        released = operator.release_redundancy(CHAIN)
        self.assertEqual((released["active"], released["mode"]), ("backup", "automatic"))
        self.assertEqual(operator.unlock_redundancy(CHAIN)["locks"], [])

        new = [(event["kind"], event.get("by")) for event in operator.redundancy_events(CHAIN, after=last)]
        self.assertEqual(new, [("override_set", "u-operator"), ("switch", "u-operator"),
                               ("override_released", "u-operator")])
        actions = [entry["action"] for entry in self.signed_in("admin").audit()["entries"]]
        self.assertIn("redundancy override backup", actions)
        self.assertIn("redundancy release", actions)

    def test_an_unknown_chain_or_leg_is_refused(self) -> None:
        operator = self.signed_in("operator")
        self.refused(404, "not_found", operator.select_redundancy_leg, "no-such-chain", "backup")
        self.refused(400, "rejected", operator.select_redundancy_leg, CHAIN, "third")
        self.assertEqual(operator.redundancy()["chains"][0]["active"], "main")

    def test_the_simulated_chain_carries_the_rds_identity(self) -> None:
        chain = self.signed_in("observer").chain()
        self.assertTrue(chain["simulated"])
        self.assertEqual({node["rds"]["pi"] for node in chain["nodes"]}, {"C201"})
        self.assertIn("NEXUS", {node["rds"]["ps"] for node in chain["nodes"]})


@unittest.skipIf(MISSING and not REQUIRED, "skipped, missing: " + ", ".join(MISSING))
class UpdatePackageTest(Installation):
    def setUp(self) -> None:
        self.assertEqual(MISSING, [], "the end-to-end tests are required here")
        super().setUp()
        self.make_accounts()

    def signature(self, package: bytes, sha256: str | None = None) -> str:
        """A .sig.json that no key has signed."""
        return json.dumps({"schema": "nexuswave-update/1", "component": "server", "version": "0.0.9",
                           "sha256": sha256 or hashlib.sha256(package).hexdigest(), "signature": "0" * 128})

    def test_a_package_that_is_not_signed_is_never_planned(self) -> None:
        admin = self.signed_in("admin")
        package = b"not a signed package"
        self.refused(422, "bad_signature_file", admin.upload_update, "server", package, "{}")
        self.refused(422, "hash_mismatch", admin.upload_update, "server", package, self.signature(package, "0" * 64))
        self.refused(422, "bad_signature", admin.upload_update, "server", package, self.signature(package))
        status = admin.update_status()
        self.assertIsNone(status["plan"])
        self.assertEqual(status["components"]["server"]["installed"], "0.0.1")
        technician = self.signed_in("technician")
        self.refused(403, "forbidden", technician.upload_update, "server", package, self.signature(package))

    def installed(self, client: "NexuswaveClient", version: str) -> dict[str, Any]:
        """Waits for the running job to end with `version` installed."""
        deadline = time.monotonic() + 20
        while True:
            status = client.update_status()
            if status["job"]["state"] != "running":
                self.assertEqual((status["job"]["state"], status["components"]["server"]["installed"]), ("done", version))
                return status["components"]["server"]
            if time.monotonic() > deadline:
                self.fail("the update did not end")
            time.sleep(0.05)

    def test_a_checked_package_is_applied_and_rolled_back(self) -> None:
        technician, admin = self.signed_in("technician"), self.signed_in("admin")
        plan = technician.check_update("server")["plan"]
        self.assertEqual((plan["component"], plan["current"], plan["version"]), ("server", "0.0.1", "0.0.2"))
        self.assertEqual(admin.update_status()["components"]["server"]["installed"], "0.0.1", "a check installs nothing")
        self.refused(403, "forbidden", technician.apply_update, plan["id"], "server")
        self.refused(400, "not_confirmed", admin.apply_update, plan["id"], "studio")
        admin.apply_update(plan["id"], "server")
        self.assertEqual(self.installed(admin, "0.0.2")["previous"], "0.0.1")
        admin.rollback_update("server", "server")
        self.installed(admin, "0.0.1")


@unittest.skipIf(FRONT_MISSING and not REQUIRED, "skipped, missing: " + ", ".join(FRONT_MISSING))
class StudioFrontTest(Installation):
    """Studio as installed: its built files and the API behind the HTTPS front of the server."""

    def setUp(self) -> None:
        self.assertEqual(FRONT_MISSING, [], "the end-to-end tests are required here")
        super().setUp()
        self.make_accounts()
        dist = Path(STUDIO_DIR).resolve() / "dist"
        self.assertTrue((dist / "index.html").is_file(), "Studio is not built")
        cert, key = self.folder / "web.crt", self.folder / "web.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-days", "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                        "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
        port = free_port()
        self.start("dist/web.mjs", {
            "NEXUSWAVE_WEB_PORT": str(port), "NEXUSWAVE_WEB_CERT": str(cert), "NEXUSWAVE_WEB_KEY": str(key),
            "NEXUSWAVE_WEB_ROOT": str(dist), "NEXUSWAVE_WEB_UPSTREAM": self.url,
            "NEXUSWAVE_WEB_SOURCE": "127.0.0.2"}, port)
        self.front = f"https://127.0.0.1:{port}"
        trusted = mock.patch.dict(os.environ, {"SSL_CERT_FILE": str(cert)})  # the certificate of this run only
        trusted.start()
        self.addCleanup(trusted.stop)
        opener = mock.patch("urllib.request._opener", None)  # one built before now would not know that certificate
        opener.start()
        self.addCleanup(opener.stop)
        self.context = ssl.create_default_context(cafile=str(cert))

    def page(self, path: str) -> tuple[str, str]:
        with urlopen(self.front + path, context=self.context, timeout=10) as answer:
            return answer.headers["content-type"], answer.read().decode("utf-8")

    def test_studio_is_served_and_its_client_reaches_the_server_and_the_events(self) -> None:
        kind, index = self.page("/")
        self.assertIn("text/html", kind)
        self.assertIn('<div id="root">', index)
        script = re.search(r'src="(/assets/[^"]+\.js)"', index)
        self.assertIsNotNone(script, "the built page names no script")
        kind, code = self.page(script.group(1))
        self.assertIn("javascript", kind)
        self.assertIn("/api/v1/", code, "the built Studio calls the API on its own address")

        operator = self.signed_in("operator", self.front)
        self.assertEqual(operator.redundancy()["chains"][0]["chain_id"], CHAIN)
        events = operator.events(idle_timeout=10)
        self.addCleanup(events.close)
        self.assertEqual(next(events), [])
        self.client().send(make_envelope("state.heartbeat", "sim-audio", {}))
        self.assertEqual([node["node_id"] for node in next(events)], ["sim-audio"])


if __name__ == "__main__":
    unittest.main()
