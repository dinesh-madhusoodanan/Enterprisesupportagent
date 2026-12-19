"""OpenTelemetry tracing + metrics (R-11).

* Ten named pipeline spans, each tagged with ticket_id, tenant_id and cohort.
* Every string attribute is scrubbed of secrets and PII twice: when set (``stage_span``) and again
  in ``ScrubbingSpanExporter`` right before export, so nothing sensitive reaches the collector.
* Metrics use low-cardinality attributes (tenant_id, cohort, ticket_type); ticket_id lives on spans.
"""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)

from app.config import settings
from app.services.redaction import redact_all

SPAN_NAMES = (
    "ticket.ingest",
    "context.synthesize",
    "rca.hypotheses",
    "draft.generate",
    "guardrail.check",
    "tone.evaluate",
    "grounding.cite",
    "hitl.review",
    "response.deliver",
    "escalate.route",
)


def scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_all(value).text
    if isinstance(value, (list, tuple)):
        return [scrub_value(v) for v in value]
    return value


def scrub_attributes(attrs: dict[str, Any] | None) -> dict[str, Any]:
    return {k: scrub_value(v) for k, v in (attrs or {}).items() if v is not None}


class ScrubbingSpanExporter(SpanExporter):
    """Wraps any exporter and re-scrubs every string attribute and event attribute before export."""

    def __init__(self, inner: SpanExporter) -> None:
        self.inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        clean = [
            ReadableSpan(
                name=s.name,
                context=s.context,
                parent=s.parent,
                resource=s.resource,
                attributes=scrub_attributes(dict(s.attributes or {})),
                events=s.events,
                links=s.links,
                kind=s.kind,
                status=s.status,
                start_time=s.start_time,
                end_time=s.end_time,
                instrumentation_scope=s.instrumentation_scope,
            )
            for s in spans
        ]
        return self.inner.export(clean)

    def shutdown(self) -> None:
        self.inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self.inner.force_flush(timeout_millis)


_resource = Resource.create({"service.name": settings.service_name})
_provider = TracerProvider(resource=_resource)
_meter_provider: MeterProvider | None = None

if settings.otel_endpoint:
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    _provider.add_span_processor(BatchSpanProcessor(ScrubbingSpanExporter(OTLPSpanExporter())))
    _meter_provider = MeterProvider(
        resource=_resource,
        metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=10000)],
    )
else:
    _meter_provider = MeterProvider(resource=_resource)

trace.set_tracer_provider(_provider)
metrics.set_meter_provider(_meter_provider)

tracer = trace.get_tracer("support-agent")
meter = metrics.get_meter("support-agent")


def add_test_exporter(exporter: SpanExporter) -> None:
    """Tests attach an in-memory exporter (wrapped by the scrubber, like production)."""
    _provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exporter)))


# ---- Metrics (names map 1:1 to the Grafana dashboard panels) ----
draft_latency = meter.create_histogram("support_draft_latency_ms", unit="ms")
review_wait = meter.create_histogram("support_customer_review_wait_s", unit="s")
guardrail_blocks = meter.create_counter("support_guardrail_blocks_total")
guardrail_leaks = meter.create_counter("support_guardrail_leaks_total")
faithfulness_checks = meter.create_counter("support_faithfulness_checks_total")
tone_mean = meter.create_histogram("support_tone_mean")
rubric_failures = meter.create_counter("support_tone_rubric_failures_total")
review_actions = meter.create_counter("support_review_actions_total")
escalation_latency = meter.create_histogram("support_escalation_handoff_s", unit="s")
handle_time = meter.create_histogram("support_handle_time_s", unit="s")
cost_per_ticket = meter.create_histogram("support_cost_usd")
tickets_ingested = meter.create_counter("support_tickets_ingested_total")


def base_attrs(ticket: Any) -> dict[str, Any]:
    return {"ticket_id": ticket.id, "tenant_id": ticket.tenant_id, "cohort": ticket.cohort}


def metric_attrs(ticket: Any) -> dict[str, Any]:
    return {"tenant_id": ticket.tenant_id, "cohort": ticket.cohort, "ticket_type": ticket.product}


@contextmanager
def stage_span(name: str, ticket: Any, **attrs: Any) -> Iterator[trace.Span]:
    if name not in SPAN_NAMES:
        raise ValueError(f"unknown pipeline span {name}")
    start = time.perf_counter()
    with tracer.start_as_current_span(name) as span:
        for k, v in scrub_attributes({**base_attrs(ticket), **attrs}).items():
            span.set_attribute(k, v)
        try:
            yield span
        except Exception as exc:
            span.set_attribute("error", True)
            span.set_attribute("error.type", type(exc).__name__)
            raise
        finally:
            span.set_attribute("duration_ms", round((time.perf_counter() - start) * 1000, 2))
