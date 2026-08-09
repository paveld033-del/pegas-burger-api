import pytest
from pydantic import ValidationError

from tests.conftest import TEST_JWT_KEY, make_test_settings


def production_kwargs(**overrides):
    kwargs = {
        "environment": "production",
        "debug": False,
        "jwt_secret_keys": [TEST_JWT_KEY],
        "database_url": "postgresql+psycopg://app:strongpass@db:5432/app",
        "redis_url": "redis://redis:6379/0",
        "celery_broker_url": "redis://redis:6379/1",
        "celery_result_backend": "redis://redis:6379/2",
        "graphql_ide_enabled": False,
        "graphql_allow_introspection": False,
        "graphql_trusted_documents_only": True,
        "graphql_require_operation_name": True,
        "refresh_cookie_secure": True,
        "cors_origins": ["https://app.example.com"],
    }
    kwargs.update(overrides)
    return kwargs


def test_valid_production_config_passes():
    settings = make_test_settings(**production_kwargs())
    assert settings.is_production


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://"])
def test_standard_postgres_url_is_normalized_for_async_psycopg(scheme):
    settings = make_test_settings(database_url=f"{scheme}app:pass@db:5432/app")
    assert settings.database_url == "postgresql+psycopg://app:pass@db:5432/app"


@pytest.mark.parametrize(
    "overrides",
    [
        {"debug": True},
        {"jwt_secret_keys": ["change-me"]},
        {"jwt_secret_keys": ["short"]},
        {"cors_origins": ["*"], "cors_allow_credentials": True},
        {"database_url": "postgresql+psycopg://pegas:pegas@db:5432/app"},
        {"redis_url": None},
        {"celery_broker_url": None},
        {"graphql_ide_enabled": True},
        {"graphql_trusted_documents_only": False},
        {"graphql_require_operation_name": False},
        {"refresh_cookie_secure": False},
    ],
)
def test_unsafe_production_config_rejected(overrides):
    with pytest.raises(ValidationError, match="unsafe production configuration"):
        make_test_settings(**production_kwargs(**overrides))


def test_development_allows_relaxed_settings():
    settings = make_test_settings(environment="development", debug=True)
    assert not settings.is_production
