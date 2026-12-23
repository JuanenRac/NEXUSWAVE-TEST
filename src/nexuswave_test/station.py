"""NEXUSWAVE-TEST - a simulated station: audio processor, IP to MPX, RDS, monitor and transmitter control nodes.

The station speaks the messages of the NEXUSWAVE contract and injects faults from seeded scenarios. This module has no
I/O: the caller gives the time and carries the messages (`nexuswave_test.station_mqtt` does it over MQTT). Every value is
made up, and there is no RF: "transmitting" is a flag that only an explicit `transmitter.start` order can set, and only
when the node was given permission for remote control.

    python -m nexuswave_test.station --scenario silence                 # print the messages, nothing is sent
    python -m nexuswave_test.station --scenario silence --mqtt mqtt://127.0.0.1:1883

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from dataclasses import dataclass
from typing import Any

from nexuswave_test.simulator import heartbeat

AUDIO = "sim-audio"
IP_MPX = "sim-ip-mpx"
RDS = "sim-rds"
MONITOR = "sim-monitor"
TRANSMITTER = "sim-tx"
NODES = (AUDIO, IP_MPX, RDS, MONITOR, TRANSMITTER)

SCHEMA_VERSION = "0.0.1"
PI, PS = "C201", "NEXUS"
PACKETS_PER_SECOND = 50
START_SECONDS = 3  # time the simulated transmitter takes to start, and also to stop

# The fault kinds, and the node each one is injected into.
FAULT_NODES = {
    "node-loss": MONITOR,           # the node is off: it says nothing, and comes back freshly started
    "silence": AUDIO,               # the audio source delivers silence
    "deviation": IP_MPX,            # the composite signal deviates too much
    "link-drop": IP_MPX,            # the node keeps running without its network
    "order-nack": TRANSMITTER,      # an interlock is open: a start is refused
    "order-timeout": TRANSMITTER,   # the node gets the orders and does not answer them
}
SCENARIO_NAMES = ("clean", *FAULT_NODES)


@dataclass(frozen=True)
class Fault:
    """A fault that holds from `start_s` (included) to `end_s` (not included)."""

    kind: str
    start_s: int
    end_s: int

    def __post_init__(self) -> None:
        if self.kind not in FAULT_NODES:
            raise ValueError(f"no such fault: {self.kind!r}")
        if not 0 <= self.start_s < self.end_s:
            raise ValueError("a fault starts at 0 or later and ends after it starts")

    @property
    def node(self) -> str:
        return FAULT_NODES[self.kind]


@dataclass(frozen=True)
class Scenario:
    name: str
    seed: int
    duration_s: int
    faults: tuple[Fault, ...]


def scenario(name: str, seed: int = 1) -> Scenario:
    """The scenario of a name. The seed chooses when the fault starts and how long it lasts."""
    if name not in SCENARIO_NAMES:
        raise ValueError(f"no such scenario: {name!r}")
    rng = random.Random(f"{name}:{seed}")
    start = rng.randint(5, 10)
    end = start + rng.randint(20, 30)
    faults = () if name == "clean" else (Fault(name, start, end),)
    return Scenario(name, seed, end + 20, faults)


@dataclass(frozen=True)
class Message:
    node: str
    topic: str
    payload: str
    retain: bool = False


def topic(node_id: str, msg_type: str) -> str:
    """The topic of an envelope message: the dots of its type become levels."""
    return f"nexuswave/{node_id}/{msg_type.replace('.', '/')}"


class Transmitter:
    """The transmitter control node: ACK or NACK at once, then done or failed, on a simulated start and stop."""

    def __init__(self, remote_control: bool = False) -> None:
        self.remote_control = remote_control
        self.reset()

    def reset(self) -> None:
        """As freshly powered: off, with nothing pending and no memory of earlier orders."""
        self.state = "off"
        self.since_s = 0
        self.pending: str | None = None
        self.answered: dict[str, tuple[str, str]] = {}

    @property
    def rf_on(self) -> bool:
        """The simulated RF flag. Nothing is transmitted."""
        return self.state == "on"

    def order(self, request_id: str, name: str, expired: bool, interlock_open: bool, now_s: int) -> tuple[str, str]:
        """(result, reason) for an order. A repeated request is answered as before and not carried out again."""
        if request_id in self.answered:
            return self.answered[request_id]
        answer = self._decide(request_id, name, expired, interlock_open, now_s)
        self.answered[request_id] = answer
        return answer

    def _decide(self, request_id: str, name: str, expired: bool, interlock_open: bool, now_s: int) -> tuple[str, str]:
        if expired:
            return "nack", "expired"
        if name == "identify":
            return "done", ""
        if name == "restart":
            return ("done", "") if self.state == "off" else ("nack", "transmitter_not_off")
        if name == "transmitter.start":
            if not self.remote_control:
                return "nack", "remote_control_off"
            if self.state != "off" or interlock_open:
                return "nack", "refused"
            self.state = "starting"
        elif name == "transmitter.stop":
            if self.state == "off":
                return "done", "already_off"
            if self.state == "stopping":
                return "nack", "refused"
            self.state = "stopping"
        else:
            return "nack", "unknown_order"
        self.since_s, self.pending = now_s, request_id
        return "ack", ""

    def tick(self, now_s: int, interlock_open: bool) -> tuple[str, str, str] | None:
        """Moves the sequence on; (request_id, result, reason) when an acknowledged order ends."""
        failed = ""
        if interlock_open and self.state in ("starting", "on"):
            self.state, failed = "off", "fault"  # an open interlock drops everything at once
        elif self.state in ("starting", "stopping") and now_s - self.since_s >= START_SECONDS:
            self.state = "on" if self.state == "starting" else "off"
        elif self.pending is not None and self.state in ("starting", "stopping"):
            return None
        if self.pending is None:
            return None
        request_id, self.pending = self.pending, None
        return request_id, "failed" if failed else "done", failed


class Station:
    """The five nodes and the faults of one scenario. `t` is the second of the scenario, `now_ms` the wall clock."""

    def __init__(self, plan: Scenario, remote_control: bool = False) -> None:
        self.plan = plan
        self.transmitter = Transmitter(remote_control)
        self.packets = 0
        self.lost = 0
        self.booted: dict[str, int] = {node: 0 for node in NODES}
        self._off: set[str] = set()

    def active(self, kind: str, t: int) -> bool:
        return any(fault.kind == kind and fault.start_s <= t < fault.end_s for fault in self.plan.faults)

    def powered(self, node: str, t: int) -> bool:
        return not (node == FAULT_NODES["node-loss"] and self.active("node-loss", t))

    def connected(self, node: str, t: int) -> bool:
        """False while the node can neither send nor receive."""
        return self.powered(node, t) and not (node == FAULT_NODES["link-drop"] and self.active("link-drop", t))

    def _noise(self, t: int, name: str, spread: float) -> float:
        return random.Random(f"{self.plan.seed}:{t}:{name}").uniform(-spread, spread)

    def measurements(self, t: int) -> dict[str, float]:
        """What the monitor node reads at the output of the chain."""
        silent = self.active("silence", t) or self.active("link-drop", t)
        return {
            "level_dbfs": -80.0 if silent else round(-18.0 + self._noise(t, "level", 1.0), 3),
            "deviation_khz": round((82.0 if self.active("deviation", t) else 62.0) + self._noise(t, "dev", 1.0), 3),
            "pilot_percent": round(9.0 + self._noise(t, "pilot", 0.2), 3),
            "rds_percent": round(2.0 + self._noise(t, "rds", 0.1), 3),
        }

    def _envelope(self, node: str, msg_type: str, payload: dict[str, Any], t: int, now_ms: int) -> Message:
        body = {"schema_version": SCHEMA_VERSION, "msg_type": msg_type, "msg_id": f"{node}-{msg_type}-{now_ms}-{t}",
                "timestamp_ms": now_ms, "source": node, "payload": payload}
        return Message(node, topic(node, msg_type), json.dumps(body))

    def _chain(self, node: str, level: float, drift: float, now_ms: int) -> Message:
        body = {"node_id": node, "level_dbfs": level, "clock_drift_ppm": drift,
                "rtp": {"received": self.packets, "lost": self.lost if node == IP_MPX else 0, "reordered": 0},
                "peak_limiter": {"enabled": False, "active": False}, "rds": {"pi": PI, "ps": PS}, "updated_ms": now_ms}
        return Message(node, f"nexuswave/{node}/chain", json.dumps(body), retain=True)

    def step(self, t: int, now_ms: int) -> list[Message]:
        """One second of the station: what the connected nodes publish. Call it once for every `t`, in order."""
        for node in NODES:
            if not self.powered(node, t):
                self._off.add(node)
            elif node in self._off:
                self._off.discard(node)
                self.booted[node] = t
                if node == TRANSMITTER:
                    self.transmitter.reset()
        # The stream goes on while the link of the receiver is down: those packets are lost.
        if self.active("link-drop", t):
            self.lost += PACKETS_PER_SECOND
        else:
            self.packets += PACKETS_PER_SECOND
        ended = self.transmitter.tick(t, self.active("order-nack", t))
        readings = self.measurements(t)
        source_level = -80.0 if self.active("silence", t) else round(-18.0 + self._noise(t, "source", 1.0), 3)
        drift = round(self._noise(t, "drift", 4.0), 3)
        messages: list[Message] = []
        for node in NODES:
            if not self.connected(node, t):
                continue
            beat = heartbeat(node, t, now_ms)
            beat["msg_id"] = f"{node}-heartbeat-{now_ms}-{t}"
            messages.append(Message(node, topic(node, "state.heartbeat"), json.dumps(beat)))
            if node == AUDIO:
                messages.append(self._chain(node, source_level, drift, now_ms))
                messages.append(self._envelope(node, "audio.source.status", {
                    "node_id": node, "source": "primary", "both_silent": self.active("silence", t)}, t, now_ms))
            elif node == IP_MPX:
                messages.append(self._chain(node, readings["level_dbfs"], drift, now_ms))
            elif node == RDS:
                messages.append(self._envelope(node, "rds.metadata.update",
                                               {"node_id": node, "pi": PI, "ps": PS}, t, now_ms))
            elif node == MONITOR:
                messages.append(self._envelope(node, "audio.mpx.status",
                                               {"node_id": node, "metrics": readings}, t, now_ms))
            else:
                messages.append(self._envelope(node, "node.health.report", {
                    "node_id": node, "status": "degraded" if self.active("order-nack", t) else "ok",
                    "uptime_s": t - self.booted[node],
                    "messages": [f"simulated transmitter {self.transmitter.state}"]}, t, now_ms))
                if ended is not None:
                    messages.append(self._result(*ended, now_ms))
        return messages

    def _result(self, request_id: str, result: str, reason: str, now_ms: int) -> Message:
        payload = {"request_id": request_id, **({"reason": reason} if reason else {})}
        body = {"schema_version": SCHEMA_VERSION, "msg_type": "node.command.result",
                "msg_id": f"{request_id}-{result}", "timestamp_ms": now_ms, "source": TRANSMITTER,
                "correlation_id": request_id, "result": result, "payload": payload}
        return Message(TRANSMITTER, topic(TRANSMITTER, "node.command.result"), json.dumps(body))

    def order(self, node: str, data: str | bytes, t: int, now_ms: int) -> list[Message]:
        """Takes a node.command that arrived for a node; returns the answer, if the node gives one."""
        if not self.connected(node, t) or (node == TRANSMITTER and self.active("order-timeout", t)):
            return []
        try:
            message = json.loads(data)
            payload = message["payload"]
            request_id, name, expires_ms = payload["request_id"], payload["name"], payload["expires_ms"]
            if message["msg_type"] != "node.command" or message["destination"] != node:
                return []
            if not (isinstance(request_id, str) and isinstance(name, str) and type(expires_ms) is int):
                return []
        except (ValueError, KeyError, TypeError):
            return []
        if node != TRANSMITTER:
            return []  # only the transmitter control node of this station takes orders
        result, reason = self.transmitter.order(request_id, name, now_ms >= expires_ms,
                                                self.active("order-nack", t), t)
        return [self._result(request_id, result, reason, now_ms)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave_test.station", description="Run a simulated station.")
    parser.add_argument("--scenario", choices=SCENARIO_NAMES, default="clean")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--seconds", type=int, help="how long to run (default: the length of the scenario)")
    parser.add_argument("--mqtt", help="publish to this broker of this computer, for example mqtt://127.0.0.1:1883")
    parser.add_argument("--remote-control", action="store_true",
                        help="let the simulated transmitter node accept transmitter.start (off by default)")
    args = parser.parse_args(argv)
    plan = scenario(args.scenario, args.seed)
    seconds = plan.duration_s if args.seconds is None else args.seconds
    if seconds < 1:
        parser.error("--seconds is 1 or more")
    station = Station(plan, args.remote_control)
    if args.mqtt is None:
        start_ms = int(time.time() * 1000)
        for t in range(seconds):
            for message in station.step(t, start_ms + t * 1000):
                print(json.dumps({"topic": message.topic, "retain": message.retain,
                                  "message": json.loads(message.payload)}))
        return 0
    from nexuswave_test.station_mqtt import run  # needs the optional MQTT library

    try:
        run(station, args.mqtt, seconds)
    except (ValueError, OSError, ImportError) as error:
        print(f"refused: {error}")
        return 2
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
