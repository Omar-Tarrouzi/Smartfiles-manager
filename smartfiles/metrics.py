"""Low-cardinality metrics. Never include query strings, identities or paths."""

import time

from flask import Response, g, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)


def instrument(app):
    registry = CollectorRegistry()
    app.extensions["metrics"] = registry
    requests = Counter("smartfiles_requests", "HTTP responses", ["status"], registry=registry)
    duration = Histogram("smartfiles_request_seconds", "HTTP latency", registry=registry)

    @app.before_request
    def start_timer():
        g.started = time.monotonic()

    @app.after_request
    def record(response):
        if request.path not in ("/metrics", "/health") and hasattr(g, "started"):
            requests.labels(str(response.status_code)).inc()
            duration.observe(time.monotonic() - g.started)
        return response

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)
