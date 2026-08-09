# Background jobs

Production Compose runs one internal Redis instance, one or more Celery
workers, exactly one Celery Beat scheduler, and Flower. Redis database 0 is
reserved for shared login throttling, database 1 for the broker, and database
2 for task results. Redis has AOF persistence with `appendfsync everysec` and
the `noeviction` policy: losing a task is safer than silently evicting it.

## Adding a task

Put a small task adapter in `src/app/tasks/` and keep business decisions in a
use case. The producer imports the task and calls `task.delay(...)` only after
the database transaction has committed. Give every task an idempotency key or
make the underlying use case idempotent: Celery is at-least-once delivery, so a
worker can retry a task after a process or network failure.

Workers acknowledge late, reject work from a lost process, prefetch one task,
and apply a 300-second hard limit by default. These settings favor predictable
recovery over maximum throughput. Set `CELERY_WORKER_CONCURRENCY=1` and
`CELERY_WORKER_REPLICAS=1` on a 1 vCPU VPS. On 2 vCPU, keep API replicas at 2
and begin with one worker at concurrency 1; increase only after a load test
shows CPU headroom.

Beat schedules periodic tasks and must remain a singleton. Its schedule file
is intentionally ephemeral; scheduled jobs should be declared in code, not
edited inside a running container. Flower is not public: it exposes metrics on
the Docker network at `flower:5555/metrics` for Prometheus or Grafana Alloy.

## Operational check

The included `app.tasks.system.ping` task is a harmless end-to-end smoke
check. Start production services, then run it from a one-off container in the
same Compose project. It must return `pong` before real business tasks are
enabled.
