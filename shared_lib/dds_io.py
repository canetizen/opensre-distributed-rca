"""
DDS transport facade. Wraps CycloneDDS DomainParticipant / Topic / Reader /
Writer creation behind a single DdsBus class so services do not deal with
QoS objects directly. QoS profiles are encoded here once and reused, matching
the reliability model documented in CLAUDE.md.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import os
from collections.abc import Callable
from threading import Thread
from typing import Generic, TypeVar

from cyclonedds.core import Qos, Policy
from cyclonedds.domain import DomainParticipant
from cyclonedds.idl import IdlStruct
from cyclonedds.pub import DataWriter, Publisher
from cyclonedds.sub import DataReader, Subscriber
from cyclonedds.topic import Topic
from cyclonedds.util import duration

from shared_lib.logging_config import get_logger

_logger = get_logger(__name__)

# Operational override: an env-var deploy-time misconfiguration that real
# DDS systems suffer from. Consumed by the dds-qos-mismatch chaos scenario.
_FORCE_QOS_ENV: str = "CMS_FORCE_QOS"

T = TypeVar("T", bound=IdlStruct)


# --- QoS profiles --------------------------------------------------------

def _qos_best_effort_volatile() -> Qos:
    """Sensor data: high-rate, lossy, freshest-wins. KEEP_LAST(10)."""
    return Qos(
        Policy.Reliability.BestEffort,
        Policy.History.KeepLast(10),
        Policy.Durability.Volatile,
    )


def _qos_reliable_keep_last(depth: int = 50) -> Qos:
    """Tactical data: must arrive, but old samples may be dropped."""
    return Qos(
        Policy.Reliability.Reliable(max_blocking_time=duration(milliseconds=200)),
        Policy.History.KeepLast(depth),
        Policy.Durability.Volatile,
    )


def _qos_reliable_transient_local() -> Qos:
    """Mission orders: late joiners must still see existing orders."""
    return Qos(
        Policy.Reliability.Reliable(max_blocking_time=duration(milliseconds=500)),
        Policy.History.KeepAll,
        Policy.Durability.TransientLocal,
    )


# Topic -> QoS map. Single point of truth.
_TOPIC_QOS: dict[str, Callable[[], Qos]] = {
    "SourceTrackTopic": _qos_best_effort_volatile,
    "TacticalTrackTopic": lambda: _qos_reliable_keep_last(50),
    "ThreatAssessmentTopic": lambda: _qos_reliable_keep_last(20),
    "MissionOrderTopic": _qos_reliable_transient_local,
    "EngagementStatusTopic": lambda: _qos_reliable_keep_last(20),
}


def qos_for(topic_name: str) -> Qos:
    """Returns the canonical QoS for a topic. Raises if unknown."""
    if topic_name not in _TOPIC_QOS:
        raise KeyError(f"no QoS profile registered for topic '{topic_name}'")
    return _TOPIC_QOS[topic_name]()


def _qos_override_from_env() -> Qos | None:
    """Returns a misconfigured QoS if the operational override is set.

    The override exists so chaos scenarios can simulate a real-world DDS
    misconfiguration without changing application code.
    """
    override = os.getenv(_FORCE_QOS_ENV)
    if override is None or override == "":
        return None
    if override == "RELIABLE_KEEP_LAST":
        _logger.warning("dds_qos_overridden_by_env", profile=override)
        return _qos_reliable_keep_last(50)
    _logger.warning("dds_qos_override_unknown", profile=override)
    return None


# --- bus facade ----------------------------------------------------------


class DdsBus:
    """Per-service DDS facade. One instance per service."""

    def __init__(self, service_name: str) -> None:
        self._service_name = service_name
        self._participant = DomainParticipant()
        self._publisher = Publisher(self._participant)
        self._subscriber = Subscriber(self._participant)
        self._readers: list[DataReader[IdlStruct]] = []
        self._listener_threads: list[Thread] = []

    # ---- writer ---------------------------------------------------------

    def writer(self, msg_type: type[T], topic_name: str, qos_override: Qos | None = None) -> "TypedWriter[T]":
        env_override = _qos_override_from_env()
        qos = qos_override or env_override or qos_for(topic_name)
        topic = Topic(self._participant, topic_name, msg_type, qos=qos)
        writer = DataWriter(self._publisher, topic, qos=qos)
        _logger.info(
            "dds_writer_ready",
            topic=topic_name,
            msg_type=msg_type.__name__,
            env_qos_override=env_override is not None,
        )
        return TypedWriter(writer)

    # ---- reader ---------------------------------------------------------

    def subscribe(
        self,
        msg_type: type[T],
        topic_name: str,
        on_message: Callable[[T], None],
        qos_override: Qos | None = None,
    ) -> None:
        """Spawns a polling thread that delivers messages to on_message.

        We use a polling thread (not a listener callback) so message handlers
        run on a normal Python thread - listener callbacks run on Cyclone's
        internal thread and must be kept tiny.
        """
        qos = qos_override if qos_override is not None else qos_for(topic_name)
        topic = Topic(self._participant, topic_name, msg_type, qos=qos)
        reader = DataReader(self._subscriber, topic, qos=qos)
        self._readers.append(reader)

        def _loop() -> None:
            while True:
                for sample in reader.take_iter(timeout=duration(seconds=1)):
                    try:
                        on_message(sample)
                    except Exception:
                        _logger.exception("subscriber_handler_failed", topic=topic_name)

        thread = Thread(target=_loop, name=f"dds-sub-{topic_name}", daemon=True)
        thread.start()
        self._listener_threads.append(thread)
        _logger.info("dds_subscriber_ready", topic=topic_name, msg_type=msg_type.__name__)


class TypedWriter(Generic[T]):
    """Thin wrapper that gives writer.write() proper typing."""

    def __init__(self, inner: DataWriter[IdlStruct]) -> None:
        self._inner = inner

    def write(self, message: T) -> None:
        self._inner.write(message)


__all__ = ["DdsBus", "TypedWriter", "qos_for"]
