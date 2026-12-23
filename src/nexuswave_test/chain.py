"""NEXUSWAVE-TEST - simulated chain AUDIO-DSP -> MPX -> RDS with injectable faults.

Everything is deterministic: the same scenario with the same seed gives the same report.
Nothing here models real hardware; latencies and faults are the ones the scenario declares.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

from nexuswave_test.simulator import tone

PACKET_MS = 5
SAMPLE_RATE_HZ = 48000
SAMPLES_PER_PACKET = SAMPLE_RATE_HZ * PACKET_MS // 1000


@dataclass(frozen=True)
class Latencies:
    """Fixed processing time of each stage, in milliseconds."""

    network_ms: float = 2.0
    audio_dsp_ms: float = 4.0
    mpx_ms: float = 3.0
    rds_ms: float = 1.0

    def total(self) -> float:
        return self.network_ms + self.audio_dsp_ms + self.mpx_ms + self.rds_ms


@dataclass(frozen=True)
class Faults:
    """Faults injected into the chain. All of them are off by default."""

    loss_probability: float = 0.0       # random RTP packet loss
    lost_sequences: frozenset[int] = frozenset()  # packets lost for sure
    jitter_ms: float = 0.0              # peak extra network delay, uniform in [0, jitter_ms]
    clock_drift_ppm: float = 0.0        # receiver clock error against the sender clock
    limiter_active: bool = False        # the peak limiter of the audio stage is on
    limiter_threshold: float = 0.8      # peak level the limiter holds
    input_amplitude: float = 0.5        # amplitude of the test tone


@dataclass(frozen=True)
class Scenario:
    name: str
    seed: int = 1
    packets: int = 200
    tone_hz: float = 1000.0
    latencies: Latencies = field(default_factory=Latencies)
    faults: Faults = field(default_factory=Faults)
    rds_period_packets: int = 40        # one RDS group every this many packets


def _limit(samples: list[float], threshold: float) -> tuple[list[float], bool]:
    """Hold the peak at the threshold by scaling the whole packet. Returns the packet and whether it acted."""
    peak = max((abs(sample) for sample in samples), default=0.0)
    if peak <= threshold or peak == 0.0:
        return samples, False
    gain = threshold / peak
    return [sample * gain for sample in samples], True


def _check(scenario: Scenario) -> None:
    """A fault that cannot happen would give a report that means nothing."""
    faults, latencies = scenario.faults, scenario.latencies
    positive = {"network_ms": latencies.network_ms, "audio_dsp_ms": latencies.audio_dsp_ms,
                "mpx_ms": latencies.mpx_ms, "rds_ms": latencies.rds_ms, "jitter_ms": faults.jitter_ms,
                "input_amplitude": faults.input_amplitude, "limiter_threshold": faults.limiter_threshold}
    for name, value in positive.items():
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite number that is not negative, got {value}")
    if not 0.0 <= faults.loss_probability <= 1.0:
        raise ValueError(f"loss_probability must be from 0 to 1, got {faults.loss_probability}")
    if not math.isfinite(faults.clock_drift_ppm):
        raise ValueError(f"clock_drift_ppm must be finite, got {faults.clock_drift_ppm}")


def run_chain(scenario: Scenario) -> dict[str, Any]:
    """Run the chain for the scenario and return a report of what each stage saw.

    Raises ValueError when the number of packets is negative or a fault or latency is impossible.
    """
    if scenario.packets < 0:
        raise ValueError(f"packets must not be negative, got {scenario.packets}")
    _check(scenario)
    rng = random.Random(scenario.seed)
    faults = scenario.faults
    source = tone(scenario.tone_hz, SAMPLE_RATE_HZ, SAMPLES_PER_PACKET * scenario.packets, faults.input_amplitude)

    received = 0
    lost: list[int] = []
    concealed = 0
    limiter_events = 0
    max_output_peak = 0.0
    max_latency_ms = 0.0
    min_latency_ms = float("inf")
    rds_groups: list[int] = []
    drift_samples = 0.0
    previous_arrival_ms = -1.0
    reordered = 0

    for sequence in range(scenario.packets):
        sent_ms = float(sequence * PACKET_MS)
        # The random draws always happen in the same order, so a fault never shifts the others.
        loss_draw = rng.random()
        jitter_draw = rng.random()
        packet = source[sequence * SAMPLES_PER_PACKET:(sequence + 1) * SAMPLES_PER_PACKET]

        drift_samples += SAMPLES_PER_PACKET * faults.clock_drift_ppm / 1_000_000

        if sequence in faults.lost_sequences or loss_draw < faults.loss_probability:
            lost.append(sequence)
            concealed += 1
            packet = [0.0] * SAMPLES_PER_PACKET  # the MPX stage inserts silence for a missing packet
            arrival_ms = sent_ms + scenario.latencies.network_ms
        else:
            received += 1
            arrival_ms = sent_ms + scenario.latencies.network_ms + jitter_draw * faults.jitter_ms
            if arrival_ms < previous_arrival_ms:
                reordered += 1
            previous_arrival_ms = arrival_ms

        if faults.limiter_active:
            packet, acted = _limit(packet, faults.limiter_threshold)
            limiter_events += 1 if acted else 0

        max_output_peak = max(max_output_peak, max((abs(sample) for sample in packet), default=0.0))
        latency = (arrival_ms - sent_ms) + scenario.latencies.audio_dsp_ms + scenario.latencies.mpx_ms \
            + scenario.latencies.rds_ms
        max_latency_ms = max(max_latency_ms, latency)
        min_latency_ms = min(min_latency_ms, latency)

        if scenario.rds_period_packets > 0 and sequence % scenario.rds_period_packets == 0:
            rds_groups.append(sequence)

    return {
        "scenario": scenario.name,
        "seed": scenario.seed,
        "packets_sent": scenario.packets,
        "packets_received": received,
        "packets_lost": len(lost),
        "lost_sequences": lost,
        "packets_concealed": concealed,
        "loss_ratio": len(lost) / scenario.packets if scenario.packets else 0.0,
        "reordered": reordered,
        "limiter_events": limiter_events,
        "max_output_peak": round(max_output_peak, 6),
        "min_latency_ms": round(min_latency_ms, 3) if scenario.packets else 0.0,
        "max_latency_ms": round(max_latency_ms, 3),
        "clock_drift_samples": round(drift_samples, 3),
        "rds_groups": len(rds_groups),
        "rds_group_sequences": rds_groups,
    }


# Deterministic scenarios with a fixed seed, used by the tests and by the command line.
SCENARIOS: dict[str, Scenario] = {
    "clean": Scenario("clean", seed=7),
    "packet-loss": Scenario("packet-loss", seed=7, faults=Faults(loss_probability=0.05)),
    "burst-loss": Scenario("burst-loss", seed=7, faults=Faults(lost_sequences=frozenset(range(50, 60)))),
    "clock-drift": Scenario("clock-drift", seed=7, packets=2000, faults=Faults(clock_drift_ppm=50.0)),
    "limiter": Scenario("limiter", seed=7, faults=Faults(limiter_active=True, input_amplitude=1.0)),
    "jitter": Scenario("jitter", seed=7, faults=Faults(jitter_ms=12.0)),
    "everything": Scenario(
        "everything", seed=7, packets=400,
        faults=Faults(loss_probability=0.02, jitter_ms=8.0, clock_drift_ppm=30.0, limiter_active=True,
                      input_amplitude=1.0)),
}
