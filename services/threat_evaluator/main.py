"""
Threat evaluator entrypoint. Wires the pure evaluator to DDS and emits a
ThreatAssessment per inbound TacticalTrack while preserving trace context.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import time
from threading import Lock

from prometheus_client import Counter, Histogram

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import get_logger
from shared_lib.messages import (
    TOPIC_TACTICAL_TRACK,
    TOPIC_THREAT_ASSESSMENT,
    TacticalTrack,
    ThreatAssessment,
)
from shared_lib.runtime import ServiceRuntime
from shared_lib.telemetry import get_tracer
from shared_lib.trace_propagation import continue_trace, to_message

from services.threat_evaluator.domain import evaluate

_logger = get_logger(__name__)
_tracer = get_tracer("cms.threat_evaluator")

_EVALUATED = Counter("cms_threat_evaluated_total", "Threat assessments produced", ["level"])
_PROC_LATENCY = Histogram(
    "cms_threat_processing_seconds",
    "Wall-clock seconds per threat evaluation",
)
_LEVEL_TRANSITIONS = Counter(
    "cms_threat_level_transitions_total",
    "Per-track threat-level transitions (excludes first observation)",
    ["from_level", "to_level"],
)


def main() -> None:
    config = ServiceConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(ThreatAssessment, TOPIC_THREAT_ASSESSMENT)

    last_level_lock = Lock()
    last_level: dict[str, str] = {}

    def _on_tactical(msg: TacticalTrack) -> None:
        with continue_trace(msg.trace_context, _tracer, "threat.evaluate") as span:
            t0 = time.perf_counter()
            assessment = evaluate(msg, to_message(span))
            writer.write(assessment)
            _PROC_LATENCY.observe(time.perf_counter() - t0)
            _EVALUATED.labels(level=assessment.threat_level).inc()
            span.set_attribute("threat.level", assessment.threat_level)
            span.set_attribute("threat.priority", assessment.priority_score)

            with last_level_lock:
                prior = last_level.get(msg.tactical_track_id)
                last_level[msg.tactical_track_id] = assessment.threat_level

            if prior is not None and prior != assessment.threat_level:
                _LEVEL_TRANSITIONS.labels(
                    from_level=prior, to_level=assessment.threat_level
                ).inc()
                _logger.info(
                    "threat_level_changed",
                    tactical_track_id=msg.tactical_track_id,
                    was=prior,
                    now=assessment.threat_level,
                    rationale=assessment.rationale,
                    priority_score=assessment.priority_score,
                )

    bus.subscribe(TacticalTrack, TOPIC_TACTICAL_TRACK, _on_tactical)

    runtime.run_until_signal()


if __name__ == "__main__":
    main()
