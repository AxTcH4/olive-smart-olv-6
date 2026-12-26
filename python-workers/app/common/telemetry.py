"""Observabilité des workers (rapport, section J) : traces OpenTelemetry vers Tempo, métriques Prometheus, logs reliés aux traces.

- Traces : la requête de change-analysis-service porte un en-tête W3C traceparent ; FastAPI le reprend, donc l'analyse
  forme une seule trace (HTTP -> RabbitMQ -> orchestrateur -> workers). Export OTLP/HTTP, désactivé si
  OTEL_TRACES_ENDPOINT est vide.
- Métriques : GET /metrics au format texte Prometheus (requêtes HTTP, durées des traitements).
- Logs : sortie standard, avec trace_id et span_id, collectée par Alloy vers Loki.
"""
from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from .. import config

SERVICE_NAME = "python-workers"

HTTP_REQUESTS = Counter(
    "olivesmart_worker_http_requests_total", "Requêtes HTTP reçues par les workers",
    ["method", "route", "status"])
HTTP_DURATION = Histogram(
    "olivesmart_worker_http_request_duration_seconds", "Durée des requêtes HTTP des workers",
    ["method", "route"], buckets=(0.05, 0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600))
WORKER_JOBS = Histogram(
    "olivesmart_worker_job_duration_seconds",
    "Durée d'un traitement complet (lecture des images, inférence du modèle, écriture), par worker et issue",
    ["worker", "outcome"], buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600, 1800))

tracer = trace.get_tracer("olivesmart.workers")

# chemins exclus des traces et des métriques : sondes de santé et lecture des métriques
_EXCLUDED = {"/health", "/metrics"}


class _TraceContextFilter(logging.Filter):
    """Ajoute trace_id et span_id à chaque ligne de log ("-" hors d'une requête tracée)."""

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = trace.get_current_span().get_span_context()
        record.trace_id = format(ctx.trace_id, "032x") if ctx.is_valid else "-"
        record.span_id = format(ctx.span_id, "016x") if ctx.is_valid else "-"
        return True


def _configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(_TraceContextFilter())
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s [" + SERVICE_NAME + ",%(trace_id)s,%(span_id)s] %(name)s : %(message)s"))
    root = logging.getLogger("olivesmart")
    root.handlers[:] = [handler]
    root.setLevel(config.LOG_LEVEL)
    root.propagate = False


def _configure_tracing() -> None:
    provider = TracerProvider(
        resource=Resource.create({"service.name": SERVICE_NAME}),
        # même taux que les services Java ; une requête déjà échantillonnée en amont reste tracée
        sampler=ParentBased(TraceIdRatioBased(config.TRACING_SAMPLING_PROBABILITY)))
    if config.OTEL_TRACES_ENDPOINT:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=config.OTEL_TRACES_ENDPOINT)))
    trace.set_tracer_provider(provider)


def setup(app: FastAPI) -> None:
    _configure_logging()
    _configure_tracing()
    FastAPIInstrumentor.instrument_app(app, excluded_urls=",".join(_EXCLUDED))
    # appels sortants (Copernicus) : même trace
    HTTPXClientInstrumentor().instrument()

    @app.middleware("http")
    async def _metrics(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", None) or "unmatched"  # modèle de route : pas d'identifiant dans les étiquettes
        if path not in _EXCLUDED:
            HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
            HTTP_DURATION.labels(request.method, path).observe(time.perf_counter() - start)
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class measure_job:
    """Mesure un traitement : span OpenTelemetry et histogramme Prometheus.

    Usage : with measure_job("image-processing"): ...
    """

    def __init__(self, worker: str):
        self.worker = worker

    def __enter__(self):
        self._span = tracer.start_as_current_span(f"{self.worker} job", attributes={"olivesmart.worker": self.worker})
        self._span.__enter__()
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        WORKER_JOBS.labels(self.worker, "error" if exc_type else "success").observe(time.perf_counter() - self._start)
        return self._span.__exit__(exc_type, exc, tb)
