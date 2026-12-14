"""Publishes request count and response time at /metrics for Prometheus."""

import time

from flask import Flask, Response, g, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

# Health checks and scrapes are not user traffic, so they are not counted.
IGNORED_PATHS = {"/health", "/ready", "/metrics"}


def init_metrics(app: Flask) -> None:
    registry = CollectorRegistry()
    requests_total = Counter(
        "http_requests_total",
        "Total HTTP requests",
        ["method", "endpoint", "status"],
        registry=registry,
    )
    request_duration = Histogram(
        "http_request_duration_seconds",
        "HTTP response time in seconds",
        ["method", "endpoint"],
        registry=registry,
    )

    @app.before_request
    def start_timer():
        g.start_time = time.perf_counter()

    @app.after_request
    def record_request(response: Response) -> Response:
        if request.path not in IGNORED_PATHS and "start_time" in g:
            # Use the route pattern (/tasks/<id>), not the real URL, so that
            # every task does not become its own time series.
            endpoint = request.url_rule.rule if request.url_rule else "unmatched"
            elapsed = time.perf_counter() - g.start_time
            requests_total.labels(
                request.method, endpoint, response.status_code
            ).inc()
            request_duration.labels(request.method, endpoint).observe(elapsed)
        return response

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)
