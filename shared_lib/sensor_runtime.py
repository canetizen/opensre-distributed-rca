"""
Sensor publishing loop shared by radar / esm / eo simulators. The loop steps
ground truth, runs a sensor-specific noise model, and publishes SourceTrack
messages on a fixed cadence. Per-sensor differences (noise scale, detection
probability, classification capability) are injected via a SensorProfile.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from threading import Event
from typing import Final

from prometheus_client import Counter, Histogram

from shared_lib.dds_io import TypedWriter
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    Position3D,
    SourceTrack,
    Velocity3D,
)
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import to_message
from shared_lib.world import GroundTruthTarget, targets_at

_logger = get_logger(__name__)
_tracer = get_tracer("cms.sensor")

_PUBLISHED = Counter("cms_sensor_published_total", "Source tracks published", ["sensor_id"])
_PUBLISH_LATENCY = Histogram(
    "cms_sensor_publish_seconds",
    "Wall-clock seconds spent generating + writing a single track",
    ["sensor_id"],
)
_DROPPED = Counter(
    "cms_sensor_undetected_total",
    "Targets the sensor failed to detect (probability miss)",
    ["sensor_id"],
)

# Periodic INFO heartbeat keeps Loki populated even in steady state, so
# investigations can cite "this sensor was alive at T" or measure actual
# throughput from logs alone.
_HEARTBEAT_INTERVAL_S: Final = 30.0


@dataclass(frozen=True)
class SensorProfile:
    """Per-sensor noise + capability characteristics."""

    sensor_id: str
    sensor_type: str            # RADAR | ESM | EO
    publish_rate_hz: float
    position_sigma_m: float     # Gaussian noise on x/y/z
    velocity_sigma_mps: float
    detection_probability: float  # [0, 1] per scan per target
    classifies: bool            # whether it labels classification or always UNKNOWN


def run_sensor_loop(
    profile: SensorProfile,
    writer: TypedWriter[SourceTrack],
    stop: Event,
) -> None:
    """Block until stop is set, publishing detections at profile.publish_rate_hz."""
    interval = 1.0 / profile.publish_rate_hz
    rng = random.Random(hash(profile.sensor_id) & 0xFFFFFFFF)

    last_heartbeat_at = time.time()
    heartbeat_published = 0
    heartbeat_dropped = 0
    _logger.info(
        "sensor_started",
        sensor_id=profile.sensor_id,
        sensor_type=profile.sensor_type,
        publish_rate_hz_target=profile.publish_rate_hz,
        detection_probability=profile.detection_probability,
    )

    while not stop.is_set():
        loop_start = time.perf_counter()
        now_s = time.time()
        ground_truth = targets_at(now_s)

        with _tracer.start_as_current_span(
            f"sensor.scan.{profile.sensor_id}",
            attributes={
                "sensor.id": profile.sensor_id,
                "sensor.type": profile.sensor_type,
                "scan.target_count": len(ground_truth),
            },
        ):
            for tgt in ground_truth:
                if rng.random() > profile.detection_probability:
                    _DROPPED.labels(sensor_id=profile.sensor_id).inc()
                    heartbeat_dropped += 1
                    continue

                track = _build_track(profile, tgt, now_s, rng)
                t0 = time.perf_counter()
                writer.write(track)
                _PUBLISH_LATENCY.labels(sensor_id=profile.sensor_id).observe(
                    time.perf_counter() - t0
                )
                _PUBLISHED.labels(sensor_id=profile.sensor_id).inc()
                heartbeat_published += 1

        if now_s - last_heartbeat_at >= _HEARTBEAT_INTERVAL_S:
            window = now_s - last_heartbeat_at
            _logger.info(
                "sensor_heartbeat",
                sensor_id=profile.sensor_id,
                sensor_type=profile.sensor_type,
                publish_rate_hz_observed=round(heartbeat_published / window, 2),
                drop_rate_hz_observed=round(heartbeat_dropped / window, 2),
                window_seconds=round(window, 1),
            )
            last_heartbeat_at = now_s
            heartbeat_published = 0
            heartbeat_dropped = 0

        elapsed = time.perf_counter() - loop_start
        if elapsed < interval:
            stop.wait(interval - elapsed)
        else:
            _logger.warning(
                "sensor_loop_overrun",
                sensor_id=profile.sensor_id,
                elapsed=elapsed,
                interval=interval,
            )


def _build_track(
    profile: SensorProfile,
    tgt: GroundTruthTarget,
    now_s: float,
    rng: random.Random,
) -> SourceTrack:
    pos_noise = lambda: rng.gauss(0.0, profile.position_sigma_m)  # noqa: E731
    vel_noise = lambda: rng.gauss(0.0, profile.velocity_sigma_mps)  # noqa: E731

    track_id = f"{profile.sensor_id}-{tgt.target_id}"
    classification = tgt.classification if profile.classifies else "UNKNOWN"
    confidence = max(0.1, min(1.0, profile.detection_probability + rng.gauss(0.0, 0.05)))

    return SourceTrack(
        track_id=track_id,
        sensor_id=profile.sensor_id,
        sensor_type=profile.sensor_type,
        timestamp_ns=int(now_s * 1e9),
        position=Position3D(
            x=tgt.x + pos_noise(),
            y=tgt.y + pos_noise(),
            z=tgt.z + pos_noise(),
        ),
        velocity=Velocity3D(
            vx=tgt.vx + vel_noise(),
            vy=tgt.vy + vel_noise(),
            vz=tgt.vz + vel_noise(),
        ),
        confidence=confidence,
        classification=classification,
        trace_context=to_message(),
    )
