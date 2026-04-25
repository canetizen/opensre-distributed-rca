"""
Helpers to convert between OpenTelemetry SpanContext and the cms.TraceContext
struct embedded in DDS messages. This is the bridge that lets us reconstruct
end-to-end traces in Tempo even though the transport (DDS) has no native trace
header concept.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from opentelemetry import trace
from opentelemetry.trace import (
    NonRecordingSpan,
    SpanContext,
    TraceFlags,
    set_span_in_context,
)

from shared_lib.messages import TraceContext


def to_message(span: trace.Span | None = None) -> TraceContext:
    """Snapshot the active span (or a given span) into a TraceContext."""
    span = span or trace.get_current_span()
    ctx = span.get_span_context() if span is not None else None
    if ctx is None or not ctx.is_valid:
        return TraceContext()
    return TraceContext(
        trace_id=format(ctx.trace_id, "032x"),
        span_id=format(ctx.span_id, "016x"),
        trace_flags=int(ctx.trace_flags),
    )


def from_message(tc: TraceContext) -> SpanContext | None:
    """Rebuild a SpanContext (remote) from an inbound DDS TraceContext."""
    if not tc.trace_id or not tc.span_id:
        return None
    try:
        trace_id = int(tc.trace_id, 16)
        span_id = int(tc.span_id, 16)
    except ValueError:
        return None
    return SpanContext(
        trace_id=trace_id,
        span_id=span_id,
        is_remote=True,
        trace_flags=TraceFlags(tc.trace_flags),
    )


@contextmanager
def continue_trace(tc: TraceContext, tracer: trace.Tracer, span_name: str) -> Iterator[trace.Span]:
    """Open a new child span linked to an inbound DDS-carried TraceContext."""
    parent = from_message(tc)
    if parent is None:
        with tracer.start_as_current_span(span_name) as span:
            yield span
        return

    parent_ctx = set_span_in_context(NonRecordingSpan(parent))
    with tracer.start_as_current_span(span_name, context=parent_ctx) as span:
        yield span
