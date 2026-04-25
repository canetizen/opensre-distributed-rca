"""
Single-call OpenTelemetry + Prometheus initialisation. Wires:
  - tracer provider with OTLP gRPC exporter (-> Tempo via collector)
  - meter provider with OTLP exporter (-> Prometheus via collector remote-write)
  - logger provider with OTLP exporter (-> Loki via collector)
  - prometheus_client HTTP /metrics server for direct scrape (Prom is happiest
    pulling, not pushing, so we keep both paths)

Services should call init_telemetry() exactly once before doing anything DDS.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import logging
from typing import Final

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import start_http_server

_INITIALISED: dict[str, bool] = {"done": False}
_TRACER_NAME: Final = "cms.shared_lib"


class _StructlogAttrFilter(logging.Filter):
    """Drop structlog-internal LogRecord attributes that the OTel SDK rejects.

    structlog stores the bound logger and original event dict on the record
    when delegating to stdlib; OTel only accepts primitive attribute values
    and warns loudly otherwise, flooding Loki with parser errors.
    """

    _DROP: Final = ("_logger", "_record", "_from_structlog")

    def filter(self, record: logging.LogRecord) -> bool:
        for attr in self._DROP:
            if hasattr(record, attr):
                try:
                    delattr(record, attr)
                except AttributeError:
                    pass
        return True


def init_telemetry(
    service_name: str,
    otlp_endpoint: str,
    metrics_port: int,
    metrics_addr: str = "0.0.0.0",
) -> None:
    """Initialise OTel + Prometheus exporters. Idempotent across re-imports."""
    if _INITIALISED["done"]:
        return

    resource = Resource.create({SERVICE_NAME: service_name})

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True))
    )
    trace.set_tracer_provider(tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=otlp_endpoint, insecure=True),
        export_interval_millis=10_000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    # Logs: route Python's stdlib logging through the OTel SDK so structured
    # log records reach Loki via the collector. structlog (configured to
    # delegate to stdlib) writes to the root logger; our boundary handler
    # captures the same records and forwards them as OTel LogRecords.
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=otlp_endpoint, insecure=True))
    )
    set_logger_provider(logger_provider)
    otel_handler = LoggingHandler(level=logging.NOTSET, logger_provider=logger_provider)
    otel_handler.addFilter(_StructlogAttrFilter())
    logging.getLogger().addHandler(otel_handler)

    # Direct Prometheus scrape endpoint (in addition to OTLP push). Two paths
    # is intentional: it lets us debug without the collector, and gives Prom
    # a stable target if the collector hiccups.
    start_http_server(port=metrics_port, addr=metrics_addr)

    _INITIALISED["done"] = True


def get_tracer(name: str = _TRACER_NAME) -> trace.Tracer:
    """Returns a tracer for the caller. Safe before init_telemetry."""
    return trace.get_tracer(name)


def get_meter(name: str = _TRACER_NAME) -> metrics.Meter:
    """Returns a meter for the caller. Safe before init_telemetry."""
    return metrics.get_meter(name)
