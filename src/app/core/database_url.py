"""Provider-neutral PostgreSQL connection URL helpers."""


def normalize_async_postgres_url(url: str) -> str:
    """Convert standard provider URLs to SQLAlchemy's psycopg async dialect."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url
