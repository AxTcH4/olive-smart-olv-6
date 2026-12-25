"""Observabilité des workers (rapport, section J) : métriques Prometheus et propagation de la trace W3C."""
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.main import app

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
TRACEPARENT = f"00-{TRACE_ID}-00f067aa0ba902b7-01"


def test_metrics_au_format_prometheus():
    with TestClient(app) as client:
        client.post("/change-detection/jobs", json={})  # requête invalide (400) : comptée quand même
        response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert 'olivesmart_worker_http_requests_total{method="POST",route="/change-detection/jobs",status="400"}' in body
    assert "olivesmart_worker_job_duration_seconds" in body
    assert 'route="/metrics"' not in body and 'route="/health"' not in body


def test_la_trace_de_change_analysis_est_reprise():
    exporter = InMemorySpanExporter()
    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    with TestClient(app) as client:
        client.post("/change-detection/jobs", json={}, headers={"traceparent": TRACEPARENT})
    spans = [s for s in exporter.get_finished_spans() if s.kind == trace.SpanKind.SERVER]
    assert spans, "aucun span serveur enregistré"
    assert format(spans[0].context.trace_id, "032x") == TRACE_ID
    assert spans[0].resource.attributes["service.name"] == "python-workers"
