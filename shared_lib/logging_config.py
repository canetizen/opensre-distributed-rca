"""
Structured logging setup routed through stdlib logging so a single root logger
fans records out to (1) stdout as single-line JSON and (2) any handler the
telemetry layer attaches (notably the OTel LoggingHandler that forwards to
Loki via the collector). Going through stdlib is what makes OTel log capture
work; structlog's PrintLoggerFactory bypasses it.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import logging
import sys

import structlog
from opentelemetry import trace


def _add_otel_context(_logger: object, _name: str, event_dict: dict[str, object]) -> dict[str, object]:
    """structlog processor that attaches the active trace_id/span_id."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span is not None else None
    if ctx is not None and ctx.is_valid:
        event_dict.setdefault("trace_id", format(ctx.trace_id, "032x"))
        event_dict.setdefault("span_id", format(ctx.span_id, "016x"))
    return event_dict


# Processors shared between structlog (in-process) and the stdlib formatter
# (records that originate from foreign libraries like uvicorn or cyclonedds).
_SHARED_PROCESSORS: list = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso"),
    _add_otel_context,
    structlog.processors.StackInfoRenderer(),
    structlog.processors.format_exc_info,
]


def configure_logging(service_name: str, level: str = "INFO") -> None:
    """Wire structlog through stdlib logging so OTel can capture every record."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Tell structlog to delegate to the stdlib logger; the actual rendering
    # happens in the ProcessorFormatter attached to the stdlib StreamHandler.
    structlog.configure(
        processors=[
            *_SHARED_PROCESSORS,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_SHARED_PROCESSORS,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    # Drop pre-existing handlers so docker logs sees a single JSON stream.
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(log_level)

    # Bind service-level context for every subsequent log line.
    structlog.contextvars.bind_contextvars(service=service_name)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Returns a configured structlog logger."""
    return structlog.get_logger(name)
