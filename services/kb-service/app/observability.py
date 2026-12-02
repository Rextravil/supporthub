"""Observabilidade compartilhada: logs estruturados e métricas Prometheus.

Cada microsserviço tem a sua própria cópia deste módulo (microsserviços não
compartilham código em tempo de execução). Ele oferece:

* ``setup_logging``: logs em formato JSON (uma linha por evento), fáceis de
  filtrar com ``docker logs`` / ``kubectl logs`` ou de enviar para o Loki.
* ``PrometheusMiddleware``: mede todas as requisições HTTP
  (``http_requests_total`` e ``http_request_duration_seconds``).
* ``metrics_response``: gera a resposta do endpoint ``/metrics`` que o
  Prometheus coleta (scrape) periodicamente.
"""
from __future__ import annotations

import json
import logging
import os
import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

SERVICE_NAME = os.getenv("SERVICE_NAME", "unknown-service")

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total de requisições HTTP recebidas",
    ["service", "method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Tempo de resposta das requisições HTTP (segundos)",
    ["service", "method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)


class JsonFormatter(logging.Formatter):
    """Formata cada registro de log como um objeto JSON em uma linha."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    """Configura o logger raiz para escrever JSON na saída padrão."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())


class PrometheusMiddleware(BaseHTTPMiddleware):
    """Middleware que registra contagem e latência de cada requisição.

    O rótulo ``path`` usa o *template* da rota (ex.: ``/tickets/{ticket_id}``)
    e não a URL real, evitando explosão de cardinalidade nas métricas.
    """

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = getattr(route, "path", "nao_mapeado")
            if path != "/metrics":
                elapsed = time.perf_counter() - start
                HTTP_REQUESTS.labels(SERVICE_NAME, request.method, path, str(status_code)).inc()
                HTTP_LATENCY.labels(SERVICE_NAME, request.method, path).observe(elapsed)


def metrics_response() -> Response:
    """Resposta no formato texto do Prometheus com todas as métricas do processo."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
