"""
Effector manager entrypoint. Receives MissionOrders and simulates an
engagement timeline (ACCEPTED -> IN_FLIGHT -> HIT|MISS) on a worker thread,
publishing each transition. Uses a small thread pool so concurrent orders do
not block one another.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import random
import time
from concurrent.futures import ThreadPoolExecutor

from prometheus_client import Counter, Histogram

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    TOPIC_ENGAGEMENT_STATUS,
    TOPIC_MISSION_ORDER,
    EngagementStatus,
    MissionOrder,
)
from shared_lib.runtime import ServiceRuntime
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import continue_trace, to_message

_logger = get_logger(__name__)
_tracer = get_tracer("cms.effector_manager")

_RECEIVED = Counter("cms_orders_received_total", "Mission orders received", ["action"])
_OUTCOMES = Counter("cms_engagement_outcomes_total", "Final engagement outcomes", ["outcome"])
_TRANSITIONS = Counter(
    "cms_engagement_transitions_total",
    "Lifecycle transitions per engagement",
    ["status"],
)
_DURATION = Histogram(
    "cms_engagement_duration_seconds",
    "Total wall-clock time of a full engagement lifecycle",
    buckets=(0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 30.0),
)

_HIT_PROBABILITY = 0.85
_FLIGHT_TIME_S = 2.5


def main() -> None:
    config = ServiceConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(EngagementStatus, TOPIC_ENGAGEMENT_STATUS)
    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="engagement")

    def _publish(order_id: str, status: str) -> None:
        writer.write(
            EngagementStatus(
                order_id=order_id,
                timestamp_ns=int(time.time() * 1e9),
                status=status,
                trace_context=to_message(),
            )
        )
        _TRANSITIONS.labels(status=status).inc()
        _logger.info(
            "engagement_status_changed",
            order_id=order_id,
            status=status,
        )

    def _engage(order: MissionOrder) -> None:
        with continue_trace(order.trace_context, _tracer, "effector.engage") as span:
            span.set_attribute("order.id", order.order_id)
            span.set_attribute("order.action", order.action)
            t0 = time.perf_counter()

            _publish(order.order_id, "ACCEPTED")
            if order.action != "ENGAGE":
                _DURATION.observe(time.perf_counter() - t0)
                return

            time.sleep(0.2)
            _publish(order.order_id, "IN_FLIGHT")

            time.sleep(_FLIGHT_TIME_S)
            outcome = "HIT" if random.random() < _HIT_PROBABILITY else "MISS"
            _publish(order.order_id, outcome)
            _OUTCOMES.labels(outcome=outcome).inc()
            _DURATION.observe(time.perf_counter() - t0)
            _logger.info(
                "engagement_resolved",
                order_id=order.order_id,
                outcome=outcome,
                target=order.tactical_track_id,
            )

    def _on_order(msg: MissionOrder) -> None:
        _RECEIVED.labels(action=msg.action).inc()
        pool.submit(_engage, msg)

    bus.subscribe(MissionOrder, TOPIC_MISSION_ORDER, _on_order)

    runtime.run_until_signal()
    pool.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
