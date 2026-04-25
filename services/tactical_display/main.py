"""
Tactical display entrypoint. Subscribes to TacticalTrack, ThreatAssessment,
MissionOrder, and EngagementStatus, then exposes the aggregated picture over
HTTP at GET /api/picture. Designed to be the operator's situational-awareness
surface and a debugging window for the rest of the lab.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

import uvicorn
from fastapi import FastAPI
from prometheus_client import Counter, Gauge, Histogram
from pydantic import Field

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    TOPIC_ENGAGEMENT_STATUS,
    TOPIC_MISSION_ORDER,
    TOPIC_TACTICAL_TRACK,
    TOPIC_THREAT_ASSESSMENT,
    EngagementStatus,
    MissionOrder,
    TacticalTrack,
    ThreatAssessment,
)
from shared_lib.runtime import ServiceRuntime
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import continue_trace

from services.tactical_display.state import TacticalPicture

_logger = get_logger(__name__)
_tracer = get_tracer("cms.tactical_display")

_RECEIVED = Counter(
    "cms_display_received_total",
    "Messages ingested by tactical display",
    ["topic"],
)
_HANDLER_LATENCY = Histogram(
    "cms_display_handler_seconds",
    "Wall-clock seconds to ingest one inbound message into the picture",
    ["topic"],
)
_TRACK_COUNT = Gauge("cms_display_active_tracks", "Tactical tracks visible to display")


class TacticalDisplayConfig(ServiceConfig):
    http_port: int = Field(8080, alias="HTTP_PORT")
    http_addr: str = Field("0.0.0.0", alias="HTTP_ADDR")


def _ts_to_message(msg: Any) -> dict[str, Any]:
    """Convert an IdlStruct dataclass to a JSON-friendly dict."""
    return asdict(msg)


def _build_app(picture: TacticalPicture, service_name: str) -> FastAPI:
    app = FastAPI(title="CMS Tactical Display", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": service_name}

    @app.get("/api/picture")
    def get_picture() -> dict[str, Any]:
        snap = picture.snapshot()
        _TRACK_COUNT.set(len(snap["tactical_tracks"]))
        return snap

    return app


def main() -> None:
    config = TacticalDisplayConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    picture = TacticalPicture()
    bus = DdsBus(config.service_name)

    def _on_tactical(msg: TacticalTrack) -> None:
        with continue_trace(msg.trace_context, _tracer, "display.ingest.TacticalTrack"):
            t0 = time.perf_counter()
            _RECEIVED.labels(topic="TacticalTrack").inc()
            picture.upsert_tactical(msg.tactical_track_id, _ts_to_message(msg))
            _HANDLER_LATENCY.labels(topic="TacticalTrack").observe(time.perf_counter() - t0)

    def _on_threat(msg: ThreatAssessment) -> None:
        with continue_trace(msg.trace_context, _tracer, "display.ingest.ThreatAssessment"):
            t0 = time.perf_counter()
            _RECEIVED.labels(topic="ThreatAssessment").inc()
            picture.upsert_threat(msg.tactical_track_id, _ts_to_message(msg))
            _HANDLER_LATENCY.labels(topic="ThreatAssessment").observe(time.perf_counter() - t0)

    def _on_order(msg: MissionOrder) -> None:
        with continue_trace(msg.trace_context, _tracer, "display.ingest.MissionOrder"):
            t0 = time.perf_counter()
            _RECEIVED.labels(topic="MissionOrder").inc()
            picture.upsert_order(msg.order_id, _ts_to_message(msg))
            _HANDLER_LATENCY.labels(topic="MissionOrder").observe(time.perf_counter() - t0)

    def _on_engagement(msg: EngagementStatus) -> None:
        with continue_trace(msg.trace_context, _tracer, "display.ingest.EngagementStatus"):
            t0 = time.perf_counter()
            _RECEIVED.labels(topic="EngagementStatus").inc()
            picture.upsert_engagement(msg.order_id, _ts_to_message(msg))
            _HANDLER_LATENCY.labels(topic="EngagementStatus").observe(time.perf_counter() - t0)

    bus.subscribe(TacticalTrack, TOPIC_TACTICAL_TRACK, _on_tactical)
    bus.subscribe(ThreatAssessment, TOPIC_THREAT_ASSESSMENT, _on_threat)
    bus.subscribe(MissionOrder, TOPIC_MISSION_ORDER, _on_order)
    bus.subscribe(EngagementStatus, TOPIC_ENGAGEMENT_STATUS, _on_engagement)

    app = _build_app(picture, config.service_name)
    uv_config = uvicorn.Config(
        app,
        host=config.http_addr,
        port=config.http_port,
        log_level=config.log_level.lower(),
        access_log=False,
    )
    server = uvicorn.Server(uv_config)
    _logger.info("http_starting", port=config.http_port)
    server.run()


if __name__ == "__main__":
    main()
