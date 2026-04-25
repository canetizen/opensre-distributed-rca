"""
Common service runtime: signal handling, lifecycle event, and the
init_telemetry + configure_logging boilerplate. A service main() typically:

    config = MyConfig()
    runtime = ServiceRuntime(config)
    runtime.start()
    bus = DdsBus(config.service_name)
    ... wire readers/writers ...
    runtime.run_until_signal()

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import signal
from threading import Event
from types import FrameType

from shared_lib.config import ServiceConfig
from shared_lib.logging_config import configure_logging, get_logger
from shared_lib.telemetry import init_telemetry

_logger = get_logger(__name__)


class ServiceRuntime:
    """Holds shutdown event and owns lifecycle hooks."""

    def __init__(self, config: ServiceConfig) -> None:
        self._config = config
        self._stop = Event()

    @property
    def stop_event(self) -> Event:
        return self._stop

    @property
    def is_stopping(self) -> bool:
        return self._stop.is_set()

    def start(self) -> None:
        configure_logging(self._config.service_name, self._config.log_level)
        init_telemetry(
            service_name=self._config.service_name,
            otlp_endpoint=self._config.otel_endpoint,
            metrics_port=self._config.metrics_port,
            metrics_addr=self._config.metrics_addr,
        )

        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGINT, self._on_signal)

        _logger.info(
            "service_starting",
            metrics_port=self._config.metrics_port,
            otlp_endpoint=self._config.otel_endpoint,
        )

    def run_until_signal(self) -> None:
        """Blocks the main thread until SIGTERM/SIGINT."""
        self._stop.wait()
        _logger.info("service_stopping")

    def _on_signal(self, signum: int, _frame: FrameType | None) -> None:
        _logger.info("signal_received", signal=signum)
        self._stop.set()
