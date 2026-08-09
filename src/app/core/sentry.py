"""Privacy-preserving optional Sentry instrumentation."""

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.types import Event, Hint

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("sentry")

_SENSITIVE_HEADERS = frozenset({"authorization", "cookie", "set-cookie", "x-api-key"})


def _redact_event(event: Event, _: Hint) -> Event | None:
    """Keep error context while preventing GraphQL input and credentials leaving the VPS."""
    event.pop("user", None)
    request = event.get("request")
    if not isinstance(request, dict):
        return event
    request.pop("data", None)
    request.pop("cookies", None)
    headers = request.get("headers")
    if isinstance(headers, dict):
        for name in list(headers):
            if name.lower() in _SENSITIVE_HEADERS:
                headers.pop(name, None)
    return event


def setup_sentry(settings: Settings, *, for_celery: bool = False) -> None:
    """Configure one process for Sentry when its DSN is intentionally supplied."""
    if not settings.sentry_dsn:
        return
    integration = CeleryIntegration() if for_celery else FastApiIntegration()
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        release=f"{settings.app_name}@{settings.app_version}+{settings.git_sha}",
        integrations=[integration],
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        before_send=_redact_event,
    )
    logger.info("sentry_configured", integration="celery" if for_celery else "fastapi")
