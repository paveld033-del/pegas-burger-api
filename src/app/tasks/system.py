"""Operational tasks used to verify worker connectivity."""

from celery import shared_task


@shared_task(name="app.tasks.system.ping", ignore_result=False)
def ping() -> str:
    """Return a deterministic value without touching business data."""
    return "pong"
