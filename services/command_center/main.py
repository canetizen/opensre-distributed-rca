"""
Command center entrypoint. Issues at most one MissionOrder per tactical track
per outstanding-order policy: HIGH/CRITICAL threats trigger ENGAGE, MEDIUM
trigger MONITOR, LOW are ignored. De-dup is handled with an in-memory set.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import time
import uuid
from threading import Lock

from prometheus_client import Counter, Histogram

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    TOPIC_MISSION_ORDER,
    TOPIC_THREAT_ASSESSMENT,
    MissionOrder,
    ThreatAssessment,
)
from shared_lib.runtime import ServiceRuntime
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import continue_trace, to_message

_logger = get_logger(__name__)
_tracer = get_tracer("cms.command_center")

_ORDERS = Counter("cms_orders_issued_total", "Mission orders published", ["action"])
_PROC_LATENCY = Histogram(
    "cms_command_processing_seconds",
    "Wall-clock seconds spent deciding + writing one mission order",
)


def main() -> None:
    config = ServiceConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(MissionOrder, TOPIC_MISSION_ORDER)

    seen_lock = Lock()
    seen: dict[str, str] = {}  # tactical_track_id -> last action

    def _decide_action(level: str) -> str | None:
        if level in ("HIGH", "CRITICAL"):
            return "ENGAGE"
        if level == "MEDIUM":
            return "MONITOR"
        return None

    def _on_threat(msg: ThreatAssessment) -> None:
        action = _decide_action(msg.threat_level)
        if action is None:
            return

        with seen_lock:
            if seen.get(msg.tactical_track_id) == action:
                return
            seen[msg.tactical_track_id] = action

        with continue_trace(msg.trace_context, _tracer, "command.issue_order") as span:
            t0 = time.perf_counter()
            order = MissionOrder(
                order_id=f"ORD-{uuid.uuid4().hex[:10]}",
                tactical_track_id=msg.tactical_track_id,
                timestamp_ns=int(time.time() * 1e9),
                action=action,
                effector_type="SAM" if action == "ENGAGE" else "NONE",
                trace_context=to_message(span),
            )
            writer.write(order)
            _PROC_LATENCY.observe(time.perf_counter() - t0)
            _ORDERS.labels(action=action).inc()
            _logger.info(
                "mission_order_issued",
                order_id=order.order_id,
                action=action,
                target=msg.tactical_track_id,
                threat_level=msg.threat_level,
            )

    bus.subscribe(ThreatAssessment, TOPIC_THREAT_ASSESSMENT, _on_threat)

    runtime.run_until_signal()


if __name__ == "__main__":
    main()
