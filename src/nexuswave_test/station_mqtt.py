"""NEXUSWAVE-TEST - carries the messages of a simulated station over MQTT, one connection per node.

Needs the `paho-mqtt` library (`pip install -e .[station]`). The broker has to be on this computer: the simulated nodes
publish made-up readings and answer orders, which must not reach a broker that real equipment uses.

A broker that asks for an account or encrypts is told through the environment, never through the command line:
NEXUSWAVE_MQTT_USERNAME, NEXUSWAVE_MQTT_PASSWORD or NEXUSWAVE_MQTT_PASSWORD_FILE and, for mqtts://,
NEXUSWAVE_MQTT_CA_FILE. Without them the station connects as before.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import ipaddress
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

from nexuswave_test.station import NODES, Message, Station

TIMEOUT_S = 10.0


def broker_address(url: str) -> tuple[str, int]:
    """(host, port) of an mqtt:// or mqtts:// address of this computer; ValueError for any other."""
    parts = urlsplit(url)
    host = parts.hostname
    if parts.scheme not in ("mqtt", "mqtts") or not host or parts.username or parts.password:
        raise ValueError("the broker address is mqtt://host:port or mqtts://host:port, without credentials")
    if host != "localhost":
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback:
            raise ValueError("the simulated station only connects to a broker of this computer")
    return host, parts.port or (8883 if parts.scheme == "mqtts" else 1883)


@dataclass(frozen=True)
class Account:
    """How the station signs in to the broker and which authority it trusts."""

    username: str = ""
    password: str = field(default="", repr=False)
    ca_file: str = ""


def account_from(url: str, env: Mapping[str, str]) -> Account:
    """The account of the environment for this address; ValueError, which never repeats a secret, when it is wrong."""
    username = env.get("NEXUSWAVE_MQTT_USERNAME", "")
    password = env.get("NEXUSWAVE_MQTT_PASSWORD", "")
    password_file = env.get("NEXUSWAVE_MQTT_PASSWORD_FILE", "")
    ca_file = env.get("NEXUSWAVE_MQTT_CA_FILE", "")
    if password_file:
        if password:
            raise ValueError("set NEXUSWAVE_MQTT_PASSWORD or NEXUSWAVE_MQTT_PASSWORD_FILE, not both")
        try:
            text = Path(password_file).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise ValueError("NEXUSWAVE_MQTT_PASSWORD_FILE cannot be read") from None
        password = text.removesuffix("\n").removesuffix("\r")
        if not password or "\n" in password or "\r" in password:
            raise ValueError("NEXUSWAVE_MQTT_PASSWORD_FILE holds one line with the password")
    if password and not username:
        raise ValueError("the MQTT password needs NEXUSWAVE_MQTT_USERNAME")
    if ca_file and urlsplit(url).scheme != "mqtts":
        raise ValueError("NEXUSWAVE_MQTT_CA_FILE needs an mqtts:// address")
    return Account(username, password, ca_file)


class Client:
    """A connection with its subscriptions confirmed; what arrives waits in `inbox` as (topic, payload)."""

    def __init__(self, url: str, subscriptions: tuple[str, ...] = (), account: Account | None = None) -> None:
        import paho.mqtt.client as mqtt  # optional dependency

        host, port = broker_address(url)
        if account is None:
            account = account_from(url, os.environ)
        self.inbox: queue.Queue[tuple[str, bytes]] = queue.Queue()
        ready = threading.Event()
        refused: list[str] = []

        def on_connect(client: Any, _data: Any, _flags: Any, code: Any, _properties: Any) -> None:
            if code != 0:
                refused.append(str(code))
                ready.set()
                return
            if subscriptions:
                client.subscribe([(filter_, 1) for filter_ in subscriptions])
            else:
                ready.set()

        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if account.username:
            self._client.username_pw_set(account.username, account.password or None)
        if urlsplit(url).scheme == "mqtts":
            # The certificate and the name of the broker are always checked; a given authority is the only one trusted.
            try:
                self._client.tls_set(ca_certs=account.ca_file or None)
            except (OSError, ValueError):
                raise OSError("NEXUSWAVE_MQTT_CA_FILE cannot be used") from None
        self._client.on_connect = on_connect
        self._client.on_subscribe = lambda *_: ready.set()
        self._client.on_message = lambda _c, _d, message: self.inbox.put((message.topic, message.payload))
        self._client.connect(host, port)
        self._client.loop_start()
        if not ready.wait(TIMEOUT_S):
            self.close()
            raise OSError("the broker did not answer")
        if refused:
            self.close()
            raise OSError(f"the broker refused the connection: {refused[0]}")

    def publish(self, topic: str, payload: str, retain: bool = False) -> None:
        info = self._client.publish(topic, payload, qos=1, retain=retain)
        info.wait_for_publish(TIMEOUT_S)
        if not info.is_published():
            raise OSError("the broker did not take a message")

    def close(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()


class StationLink:
    """Connects the nodes of a station according to its faults and passes their messages both ways."""

    def __init__(self, station: Station, url: str, clock_ms: Callable[[], int] = lambda: int(time.time() * 1000)) -> None:
        broker_address(url)
        self.station = station
        self.url = url
        self.clock_ms = clock_ms
        self.clients: dict[str, Client] = {}
        self.t = 0

    def _send(self, messages: list[Message]) -> None:
        for message in messages:
            client = self.clients.get(message.node)
            if client is not None:
                client.publish(message.topic, message.payload, message.retain)

    def tick(self, t: int) -> list[Message]:
        """One second of the station: connections follow the faults, orders are answered, then the nodes publish."""
        self.t = t
        for node in NODES:
            if self.station.connected(node, t):
                if node not in self.clients:
                    self.clients[node] = Client(self.url, (f"nexuswave/{node}/node/command",))
            elif node in self.clients:
                self.clients.pop(node).close()
        self.pump()
        messages = self.station.step(t, self.clock_ms())
        self._send(messages)
        return messages

    def pump(self) -> None:
        """Answers the orders that have arrived."""
        for node, client in list(self.clients.items()):
            while True:
                try:
                    _topic, data = client.inbox.get_nowait()
                except queue.Empty:
                    break
                self._send(self.station.order(node, data, self.t, self.clock_ms()))

    def close(self) -> None:
        while self.clients:
            self.clients.popitem()[1].close()


def run(station: Station, url: str, seconds: int) -> None:
    """Runs the station in real time against a broker."""
    link = StationLink(station, url)
    try:
        start = time.monotonic()
        for t in range(seconds):
            link.tick(t)
            while time.monotonic() < start + t + 1:
                time.sleep(0.05)
                link.pump()
    finally:
        link.close()
