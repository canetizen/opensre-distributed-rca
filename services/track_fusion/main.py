"""
Track fusion entrypoint. Wires the pure FusionEngine to DDS: subscribes to
SourceTrackTopic, hands every received track to the engine, and publishes
the resulting TacticalTrack on TacticalTrackTopic. All correlation is
single-threaded for determinism; the DDS subscriber thread funnels into
this thread via a queue.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import os
import queue
import resource
import time
from queue import Queue

from prometheus_client import Counter, Gauge, Histogram
from pydantic import Field

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    TOPIC_SOURCE_TRACK,
    TOPIC_TACTICAL_TRACK,
    SourceTrack,
    TacticalTrack,
)
from shared_lib.runtime import ServiceRuntime
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import continue_trace, to_message

from services.track_fusion.domain import FusionEngine, FusionParameters

_logger = get_logger(__name__)
_tracer = get_tracer("cms.track_fusion")

_INGESTED = Counter("cms_fusion_ingested_total", "Source tracks ingested", ["sensor_id"])
_PUBLISHED = Counter("cms_fusion_published_total", "Tactical tracks published")
_PROC_LATENCY = Histogram("cms_fusion_processing_seconds", "Wall-clock per source track")
_QUEUE_DEPTH = Gauge("cms_fusion_queue_depth", "Pending source tracks awaiting fusion")
_ACTIVE_TRACKS = Gauge("cms_fusion_active_tracks", "Currently maintained tactical tracks")
_MEMORY_BYTES = Gauge("cms_fusion_memory_bytes", "Process resident set size (bytes)")
_CONTRIB_CHANGED = Counter(
    "cms_fusion_contributors_changed_total",
    "TacticalTrack contributing_sensors set changed between consecutive publishes",
    ["change"],
)


def _process_rss_bytes() -> int:
    """Resident set size of the current process.

    Linux reports ru_maxrss in KiB; this matches what `docker stats` shows.
    """
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


class TrackFusionConfig(ServiceConfig):
    correlation_distance_m: float = Field(500.0, alias="CORRELATION_DISTANCE_M")
    correlation_window_s: float = Field(3.0, alias="CORRELATION_WINDOW_S")
    queue_max: int = Field(10_000, alias="QUEUE_MAX")


def main() -> None:
    config = TrackFusionConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(TacticalTrack, TOPIC_TACTICAL_TRACK)

    engine = FusionEngine(
        FusionParameters(
            max_association_distance_m=config.correlation_distance_m,
            track_timeout_s=config.correlation_window_s,
        )
    )

    inbox: Queue[SourceTrack] = Queue(maxsize=config.queue_max)

    # Chaos hook: when CMS_LEAK_RATE_BYTES is set, retain an unbounded list
    # of byte buffers proportional to ingest. Used by the memory-leak chaos
    # scenario; never enabled in canonical deployments.
    _leak_bytes_per_track = int(os.getenv("CMS_LEAK_RATE_BYTES", "0"))
    _leak_buffer: list[bytes] = []

    # Per-track snapshot of the last published contributor set; lets us
    # log when a sensor disappears from a tactical track (the canonical
    # signal of dds-qos-mismatch and other transport-layer drops).
    last_contributors: dict[str, frozenset[str]] = {}

    def _on_source(msg: SourceTrack) -> None:
        try:
            inbox.put_nowait(msg)
            _QUEUE_DEPTH.set(inbox.qsize())
        except queue.Full:
            _logger.warning("fusion_queue_full_dropping", track_id=msg.track_id)

    bus.subscribe(SourceTrack, TOPIC_SOURCE_TRACK, _on_source)

    iteration = 0

    while not runtime.is_stopping:
        try:
            src = inbox.get(timeout=0.5)
        except queue.Empty:
            _ACTIVE_TRACKS.set(engine.active_tracks)
            _MEMORY_BYTES.set(_process_rss_bytes())
            continue

        _QUEUE_DEPTH.set(inbox.qsize())
        _INGESTED.labels(sensor_id=src.sensor_id).inc()

        if _leak_bytes_per_track > 0:
            _leak_buffer.append(b"\x00" * _leak_bytes_per_track)

        with continue_trace(src.trace_context, _tracer, "fusion.ingest") as span:
            t0 = time.perf_counter()
            tactical = engine.ingest(src)
            tactical = TacticalTrack(
                tactical_track_id=tactical.tactical_track_id,
                timestamp_ns=tactical.timestamp_ns,
                position=tactical.position,
                velocity=tactical.velocity,
                confidence=tactical.confidence,
                classification=tactical.classification,
                contributing_sensors=tactical.contributing_sensors,
                contributing_track_ids=tactical.contributing_track_ids,
                trace_context=to_message(span),
            )
            writer.write(tactical)
            _PROC_LATENCY.observe(time.perf_counter() - t0)
            _PUBLISHED.inc()
            _ACTIVE_TRACKS.set(engine.active_tracks)
            span.set_attribute("tactical_track_id", tactical.tactical_track_id)

        new_contributors = frozenset(tactical.contributing_sensors)
        prior = last_contributors.get(tactical.tactical_track_id)
        if prior is not None and prior != new_contributors:
            added = sorted(new_contributors - prior)
            removed = sorted(prior - new_contributors)
            change = "removed" if removed else "added"
            _CONTRIB_CHANGED.labels(change=change).inc()
            _logger.info(
                "tactical_track_contributors_changed",
                tactical_track_id=tactical.tactical_track_id,
                was=sorted(prior),
                now=sorted(new_contributors),
                added=added,
                removed=removed,
            )
        last_contributors[tactical.tactical_track_id] = new_contributors

        iteration += 1
        # Sample RSS roughly once per second at full ingest rate (~45 msg/s).
        if iteration % 50 == 0:
            _MEMORY_BYTES.set(_process_rss_bytes())


if __name__ == "__main__":
    main()
