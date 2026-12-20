"""NEXUSWAVE-TEST - a simulated node and test signals.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import math
import time
from typing import Any


def heartbeat(node_id: str, sequence: int, timestamp_ms: int | None = None) -> dict[str, Any]:
    """A state.heartbeat message of the contract, as a node would send it."""
    stamp = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    return {"schema_version": "0.0.1", "msg_type": "state.heartbeat", "msg_id": f"{node_id}-{sequence}",
            "timestamp_ms": stamp, "source": node_id, "payload": {"simulated": True, "sequence": sequence}}


def tone(frequency_hz: float, sample_rate_hz: int, count: int, amplitude: float = 1.0) -> list[float]:
    """A sine test tone as a list of samples."""
    if sample_rate_hz <= 0 or not 0 <= frequency_hz <= sample_rate_hz / 2:
        raise ValueError("frequency out of range for the sample rate")
    return [amplitude * math.sin(2 * math.pi * frequency_hz * n / sample_rate_hz) for n in range(count)]
