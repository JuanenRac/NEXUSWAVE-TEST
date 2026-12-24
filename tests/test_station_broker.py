"""NEXUSWAVE-TEST - end to end: accounts, access list and TLS of a real broker with a built NEXUSWAVE-SERVER.

Needs what `test_station_e2e.py` needs, and the programs `mosquitto_passwd` and `openssl`. Everything is made for the run
and thrown away: passwords, authority and certificate. No RF exists here.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from test_station_e2e import MISSING, REQUIRED, SERVER_DIR, free_port, until

from nexuswave_test import station as st
from nexuswave_test.station_mqtt import Account, Client

SERVER, NODE, OTHER = "nexuswave-server", st.RDS, st.MONITOR
MISSING_HERE = MISSING + [name for name in ("mosquitto_passwd", "openssl") if not shutil.which(name)]

# The example of docs/DEPLOY.md of NEXUSWAVE-SERVER: each node signs in with its node id and has only its own topics.
ACCESS = f"""user {SERVER}
topic read nexuswave/#
topic write nexuswave/+/node/command/#

pattern readwrite nexuswave/%u/#
"""


@unittest.skipIf(MISSING_HERE and not REQUIRED, "skipped, missing: " + ", ".join(MISSING_HERE))
class BrokerSecurityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.assertEqual(MISSING_HERE, [], "the end-to-end tests are required here")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.passwords = {name: secrets.token_urlsafe(16) for name in (SERVER, NODE, OTHER)}
        accounts = self.folder / "passwords"
        accounts.touch(mode=0o600)
        for name, password in self.passwords.items():
            subprocess.run(["mosquitto_passwd", "-b", str(accounts), name, password], check=True, capture_output=True)
        (self.folder / "access").write_text(ACCESS, encoding="utf-8")
        self.authority = self.certificate("broker")
        self.stranger = self.certificate("stranger")
        port = free_port()
        config = self.folder / "mosquitto.conf"
        config.write_text(
            f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {accounts}\n"
            f"acl_file {self.folder / 'access'}\ncertfile {self.authority}\nkeyfile {self.folder / 'broker.key'}\n",
            encoding="utf-8")
        self.spawn([shutil.which("mosquitto"), "-c", str(config)])
        self.broker = f"mqtts://127.0.0.1:{port}"
        until("the broker", lambda: self.takes(NODE))

    def certificate(self, name: str) -> str:
        """A certificate of its own authority for 127.0.0.1, valid for a day."""
        path = self.folder / f"{name}.crt"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", f"/CN={name}",
                        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(self.folder / f"{name}.key"),
                        "-out", str(path)], check=True, capture_output=True)
        return str(path)

    def spawn(self, command: list[str], **options: object) -> None:
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)

    def account(self, name: str, password: str | None = None, ca_file: str | None = None) -> Account:
        return Account(name, self.passwords[name] if password is None else password, ca_file or self.authority)

    def client(self, account: Account) -> Client:
        link = Client(self.broker, account=account)
        self.addCleanup(link.close)
        return link

    def takes(self, name: str) -> bool:
        try:
            Client(self.broker, account=self.account(name)).close()
            return True
        except OSError:
            return False

    def server(self, password: str, ca_file: str) -> str:
        port, token = free_port(), secrets.token_urlsafe(32)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("NEXUSWAVE_") and key != "STATE_DIRECTORY"}
        env.update(NEXUSWAVE_PORT=str(port), NEXUSWAVE_ADMIN_TOKEN=token, NEXUSWAVE_MQTT_URL=self.broker,
                   NEXUSWAVE_MQTT_USERNAME=SERVER, NEXUSWAVE_MQTT_PASSWORD=password, NEXUSWAVE_MQTT_CA_FILE=ca_file)
        self.spawn([shutil.which("node") or "node", "dist/server.mjs"], cwd=Path(SERVER_DIR).resolve(), env=env)
        url = f"http://127.0.0.1:{port}"
        self.token = token
        until("the server", lambda: self.answers(url), 30)
        return url

    def get(self, url: str) -> dict:
        with urlopen(Request(url, headers={"authorization": f"Bearer {self.token}"}), timeout=10) as response:
            return json.load(response)

    def answers(self, url: str) -> bool:
        try:
            self.get(url + "/api/v1/system")
            return True
        except OSError:
            return False

    def link_of(self, url: str) -> str:
        return self.get(url + "/api/v1/system")["health"]["mqtt"]

    def test_the_station_signs_in_with_its_account_only_and_over_the_right_authority(self) -> None:
        self.client(self.account(NODE))
        for refused in (self.account(NODE, "wrong"), Account(ca_file=self.authority),
                        self.account(NODE, ca_file=self.stranger)):
            with self.assertRaises(OSError):
                self.client(refused)

    def test_the_server_links_with_its_account_and_a_node_only_speaks_for_itself(self) -> None:
        url = self.server(self.passwords[SERVER], self.authority)
        until("the broker link of the server", lambda: self.link_of(url) == "connected", 30)
        node = self.client(self.account(NODE))
        heartbeat = next(message for message in st.Station(st.scenario("clean")).step(0, int(time.time() * 1000))
                         if message.node == NODE and message.topic.endswith("/state/heartbeat"))
        other = next(message for message in st.Station(st.scenario("clean")).step(0, int(time.time() * 1000))
                     if message.node == OTHER and message.topic.endswith("/state/heartbeat"))
        # The broker drops what one node says in the name of another; its own message, sent after, arrives.
        node.publish(other.topic, other.payload)
        node.publish(heartbeat.topic, heartbeat.payload)

        def listed() -> set[str]:
            return {entry["node_id"] for entry in self.get(url + "/api/v1/nodes")["nodes"]}

        until("the node", lambda: NODE in listed())
        self.assertNotIn(OTHER, listed())

    def test_the_server_is_not_linked_with_a_wrong_password_or_authority(self) -> None:
        for password, authority in (("wrong", self.authority), (self.passwords[SERVER], self.stranger)):
            url = self.server(password, authority)
            time.sleep(3)  # time enough for the link that the right settings make at once
            self.assertNotEqual(self.link_of(url), "connected")


if __name__ == "__main__":
    unittest.main()
