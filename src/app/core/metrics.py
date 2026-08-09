"""Prometheus metrics.

All labels are bounded-cardinality: route templates (not raw URLs), known
operation names (unknown ones collapse to "other"), status classes.
"""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests",
    labelnames=("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    labelnames=("method", "route"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
HTTP_ACTIVE = Gauge("http_requests_active", "In-flight HTTP requests")

GRAPHQL_OPERATIONS = Counter(
    "graphql_operations_total",
    "GraphQL operations",
    labelnames=("operation_name", "operation_type", "status"),
)
GRAPHQL_DURATION = Histogram(
    "graphql_operation_duration_seconds",
    "GraphQL operation duration",
    labelnames=("operation_name", "operation_type"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

DB_POOL_CHECKED_OUT = Gauge("db_pool_connections_checked_out", "DB pool connections in use")
DB_POOL_SIZE = Gauge("db_pool_size", "DB pool size")
CELERY_QUEUE_DEPTH = Gauge(
    "celery_queue_depth",
    "Tasks waiting in a Celery Redis queue (does not include active tasks)",
    labelnames=("queue",),
)
