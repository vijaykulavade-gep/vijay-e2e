"""Observability setup: structured logging, Prometheus metrics, OpenTelemetry tracing.

Call the three setup functions from the app lifespan / create_app as appropriate.
"""

import logging

from fastapi import FastAPI

from app.config import Settings
from app.middleware.correlation_id import get_correlation_id


# ---------------------------------------------------------------------------
# Structured logging
# ---------------------------------------------------------------------------

class CorrelationIdFilter(logging.Filter):
    """Injects the current request's correlation ID into every log record
    so it appears in the structured JSON output alongside the message."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id() or "-"  # type: ignore[attr-defined]
        return True


def setup_logging(settings: Settings) -> None:
    """Replace the root logger's handlers with a single structured JSON handler."""
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)

    fmt = (
        '{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s",'
        '"correlation_id":"%(correlation_id)s","message":"%(message)s"}'
    )
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(fmt))
    handler.addFilter(CorrelationIdFilter())

    root = logging.getLogger()
    root.setLevel(log_level)
    root.handlers.clear()
    root.addHandler(handler)

    # Silence noisy third-party loggers in non-debug environments
    if log_level > logging.DEBUG:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)


# ---------------------------------------------------------------------------
# Prometheus metrics
# ---------------------------------------------------------------------------

def setup_metrics(app: FastAPI) -> None:
    """Expose a /metrics endpoint with standard HTTP instrumentation counters."""
    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator(
        should_group_status_codes=False,
        excluded_handlers=[r"/health/.*", r"/metrics"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


# ---------------------------------------------------------------------------
# OpenTelemetry distributed tracing
# ---------------------------------------------------------------------------

def setup_tracing(app: FastAPI, settings: Settings) -> None:
    """Auto-instrument FastAPI with W3C Trace Context propagation.

    Exports spans via OTLP HTTP if OTEL_EXPORTER_OTLP_ENDPOINT is configured;
    otherwise traces are kept in-process (useful for local development).
    """
    from opentelemetry import trace
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    resource = Resource.create(
        {
            "service.name": "sourcing-event-service",
            "service.version": "1.0.0",
            "deployment.environment": settings.app_env,
        }
    )
    provider = TracerProvider(resource=resource)

    if settings.otel_exporter_otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            exporter = OTLPSpanExporter(
                endpoint=f"{settings.otel_exporter_otlp_endpoint.rstrip('/')}/v1/traces"
            )
            provider.add_span_processor(BatchSpanProcessor(exporter))
        except ImportError:
            logging.getLogger(__name__).warning(
                "opentelemetry-exporter-otlp-proto-http not installed; "
                "OTEL_EXPORTER_OTLP_ENDPOINT is set but tracing export is disabled."
            )

    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
